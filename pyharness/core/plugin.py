from __future__ import annotations

import asyncio
import contextvars
import heapq
import importlib.metadata
import inspect
import logging
from abc import ABC, abstractmethod
from typing import Any, Callable

logger = logging.getLogger(__name__)

_MISSING = object()
_DEFAULT_PROFILES: frozenset[str] = frozenset({"enterprise", "standalone", "headless"})


class _EffectEntry:
    """Internal handle tracking a single registered cleanup callback."""

    __slots__ = ("dispose_fn", "disposed")

    def __init__(self, dispose_fn: Callable[[], Any]) -> None:
        self.dispose_fn = dispose_fn
        self.disposed = False


class HarnessPlugin(ABC):
    """
    Cordis-inspired declarative plugin contract for PyHarness runtime extensions.

    Each plugin declares its unique `name`, optional `requires` dependency names
    (other plugins or registered services), and supported deployment `profiles`
    (`enterprise`, `standalone`, `headless`), wiring services/effects inside `install()`.
    Optional `get_router()` and `get_ui_manifest()` hooks expose HTTP APIs and UI panels.
    """

    name: str
    profiles: frozenset[str] = _DEFAULT_PROFILES
    requires: tuple[str, ...] = ()

    @abstractmethod
    async def install(self, ctx: PluginContext) -> None:
        raise NotImplementedError

    def get_router(self, ctx: PluginContext) -> Any | None:
        """Optional hook returning a FastAPI APIRouter (or compatible router) to mount."""
        return None

    def get_ui_manifest(self, ctx: PluginContext) -> dict[str, Any] | None:
        """Optional hook returning UI extension panel metadata for dynamic discovery."""
        return None


class PluginContext:
    """
    Cordis-inspired microkernel service container and lifecycle scope manager.

    Responsibilities:
    1. Profile-aware plugin mounting (`mount`, `mount_all`) with dependency validation,
       topological dependency ordering, circular-dependency detection, duplicate protection,
       and atomic rollback if `install()` raises partway through.
    2. Scoped service registration (`provide` / `get` / `has`) that automatically binds
       teardown effects to the currently installing plugin scope.
    3. Extension collection (`collect_routers` / `collect_ui_manifests`) across mounted plugins.
    4. Deterministic LIFO effect unwinding (`effect` / `unmount` / `shutdown`) supporting
       both synchronous and asynchronous disposers.
    """

    def __init__(
        self,
        profile: str = "enterprise",
        config: dict[str, Any] | None = None,
    ) -> None:
        self.profile = profile
        self.config: dict[str, Any] = dict(config or {})
        self._services: dict[str, Any] = {}
        self._mounted: dict[str, HarnessPlugin] = {}
        self._mounting: set[str] = set()
        self._effects: dict[str, list[_EffectEntry]] = {}
        self._root_effects: list[_EffectEntry] = []
        self._active_scope: contextvars.ContextVar[str | None] = contextvars.ContextVar(
            f"pyharness_plugin_scope_{id(self)}",
            default=None,
        )

    def provide(self, name: str, service: Any) -> None:
        """
        Register a named service on this context.

        When invoked within an active plugin `install()` scope, automatically registers
        a cleanup effect so unmounting that plugin removes the service it provided.
        """
        if not name:
            raise ValueError("Service name must be a non-empty string.")
        self._services[name] = service

        scope = self._active_scope.get()
        if scope is not None:
            def _remove_service() -> None:
                if self._services.get(name) is service:
                    self._services.pop(name, None)

            self.effect(_remove_service)

    def get(self, name: str, default: Any = _MISSING) -> Any:
        """Retrieve a registered service by name, raising `KeyError` if absent and no default."""
        if name in self._services:
            return self._services[name]
        if default is not _MISSING:
            return default
        raise KeyError(f"Service '{name}' is not registered in PluginContext.")

    def has(self, name: str) -> bool:
        """Return True if a service with the given name is currently registered."""
        return name in self._services

    def effect(self, dispose_fn: Callable[[], Any]) -> Callable[[], None]:
        """
        Register a sync or async cleanup callback under the current plugin scope
        (or root scope if called outside `mount()`), returning an idempotent manual
        dispose closure.
        """
        entry = _EffectEntry(dispose_fn)
        scope = self._active_scope.get()
        target_list = self._effects.setdefault(scope, []) if scope is not None else self._root_effects
        target_list.append(entry)

        def _manual_dispose() -> None:
            if entry.disposed:
                return
            entry.disposed = True
            try:
                target_list.remove(entry)
            except ValueError:
                pass
            result = entry.dispose_fn()
            if inspect.isawaitable(result):
                try:
                    loop = asyncio.get_running_loop()
                except RuntimeError:
                    asyncio.run(result)
                else:
                    loop.create_task(result)

        return _manual_dispose

    @staticmethod
    async def _run_effects_lifo(
        entries: list[_EffectEntry],
        *,
        suppress_errors: bool = False,
    ) -> None:
        first_error: Exception | None = None
        for entry in reversed(entries):
            if entry.disposed:
                continue
            entry.disposed = True
            try:
                result = entry.dispose_fn()
                if inspect.isawaitable(result):
                    await result
            except Exception as exc:
                if not suppress_errors and first_error is None:
                    first_error = exc
        if first_error is not None:
            raise first_error

    async def mount(self, plugin: HarnessPlugin) -> bool:
        """
        Mount a plugin if its `profiles` include `self.profile` and it is not already mounted.

        Validates every requirement in `plugin.requires` is already mounted or registered
        as a service. If `plugin.install(self)` raises an exception, all partial effects
        and services registered during that install are unwound in LIFO order before re-raising.
        """
        plugin_name = getattr(plugin, "name", "")
        if not plugin_name:
            raise ValueError("HarnessPlugin must define a non-empty 'name'.")
        if self.profile not in plugin.profiles:
            return False
        if plugin_name in self._mounted or plugin_name in self._mounting:
            return False

        for req in getattr(plugin, "requires", ()) or ():
            if req not in self._mounted and req not in self._services:
                raise RuntimeError(
                    f"Plugin '{plugin_name}' requires missing dependency '{req}'."
                )

        self._mounting.add(plugin_name)
        self._effects[plugin_name] = []
        token = self._active_scope.set(plugin_name)
        try:
            await plugin.install(self)
        except BaseException:
            partial_effects = self._effects.pop(plugin_name, [])
            await self._run_effects_lifo(partial_effects, suppress_errors=True)
            raise
        finally:
            self._active_scope.reset(token)
            self._mounting.discard(plugin_name)

        self._mounted[plugin_name] = plugin
        return True

    async def mount_all(self, plugins: list[HarnessPlugin]) -> list[str]:
        """
        Topologically sort `plugins` according to `requires` (matching plugin names within
        the batch), reject circular dependencies with `ValueError`, and mount in order.
        """
        by_name: dict[str, HarnessPlugin] = {}
        order_index: dict[str, int] = {}
        for idx, plugin in enumerate(plugins):
            plugin_name = getattr(plugin, "name", "")
            if not plugin_name:
                raise ValueError("HarnessPlugin must define a non-empty 'name'.")
            if plugin_name not in by_name:
                by_name[plugin_name] = plugin
                order_index[plugin_name] = idx

        in_degree: dict[str, int] = {name: 0 for name in by_name}
        dependents: dict[str, list[str]] = {name: [] for name in by_name}
        internal_deps: dict[str, list[str]] = {}

        for name, plugin in by_name.items():
            seen_deps: set[str] = set()
            deps_for_name: list[str] = []
            for req in getattr(plugin, "requires", ()) or ():
                if req == name:
                    raise ValueError(
                        f"Circular plugin dependency detected: {name} -> {name}"
                    )
                if req in by_name and req not in seen_deps:
                    seen_deps.add(req)
                    deps_for_name.append(req)
                    dependents[req].append(name)
                    in_degree[name] += 1
            internal_deps[name] = deps_for_name

        ready: list[tuple[int, str]] = [
            (order_index[name], name)
            for name, deg in in_degree.items()
            if deg == 0
        ]
        heapq.heapify(ready)

        ordered_names: list[str] = []
        while ready:
            _, current = heapq.heappop(ready)
            ordered_names.append(current)
            for dep_name in dependents[current]:
                in_degree[dep_name] -= 1
                if in_degree[dep_name] == 0:
                    heapq.heappush(ready, (order_index[dep_name], dep_name))

        if len(ordered_names) < len(by_name):
            remaining = [name for name in by_name if in_degree[name] > 0]
            cycle_path = self._find_dependency_cycle(remaining, internal_deps)
            raise ValueError(
                f"Circular plugin dependency detected: {' -> '.join(cycle_path)}"
            )

        mounted_names: list[str] = []
        for name in ordered_names:
            if await self.mount(by_name[name]):
                mounted_names.append(name)
        return mounted_names

    @staticmethod
    def _find_dependency_cycle(
        nodes: list[str],
        deps_map: dict[str, list[str]],
    ) -> list[str]:
        node_set = set(nodes)
        visited: set[str] = set()
        stack: list[str] = []
        in_stack: dict[str, int] = {}

        def _dfs(node: str) -> list[str] | None:
            visited.add(node)
            in_stack[node] = len(stack)
            stack.append(node)
            for nxt in deps_map.get(node, ()):
                if nxt not in node_set:
                    continue
                if nxt in in_stack:
                    return stack[in_stack[nxt] :] + [nxt]
                if nxt not in visited:
                    found = _dfs(nxt)
                    if found is not None:
                        return found
            stack.pop()
            in_stack.pop(node, None)
            return None

        for n in nodes:
            if n not in visited:
                cycle = _dfs(n)
                if cycle is not None:
                    return cycle
        return nodes

    def collect_routers(self) -> list[Any]:
        """Collect non-None routers exposed by mounted plugins in mount order."""
        routers: list[Any] = []
        for plugin in self._mounted.values():
            getter = getattr(plugin, "get_router", None)
            if callable(getter):
                router = getter(self)
                if router is not None:
                    routers.append(router)
        return routers

    def collect_ui_manifests(self) -> list[dict[str, Any]]:
        """Collect non-None UI manifests exposed by mounted plugins in mount order."""
        manifests: list[dict[str, Any]] = []
        for name, plugin in self._mounted.items():
            getter = getattr(plugin, "get_ui_manifest", None)
            if callable(getter):
                manifest = getter(self)
                if manifest is not None:
                    item = dict(manifest)
                    item["plugin"] = name
                    manifests.append(item)
        return manifests

    async def unmount(self, plugin_name: str) -> bool:
        """
        Unmount a previously mounted plugin, executing all of its registered effects
        in strict LIFO reverse order (supporting both sync and async disposers).
        """
        if plugin_name not in self._mounted:
            return False
        self._mounted.pop(plugin_name, None)
        entries = self._effects.pop(plugin_name, [])
        await self._run_effects_lifo(entries, suppress_errors=False)
        return True

    async def shutdown(self) -> None:
        """Unmount all mounted plugins in reverse mount order and run any root effects."""
        first_error: Exception | None = None
        for plugin_name in list(reversed(list(self._mounted.keys()))):
            try:
                await self.unmount(plugin_name)
            except Exception as exc:
                if first_error is None:
                    first_error = exc

        if self._root_effects:
            root_entries = self._root_effects
            self._root_effects = []
            try:
                await self._run_effects_lifo(root_entries, suppress_errors=False)
            except Exception as exc:
                if first_error is None:
                    first_error = exc

        if first_error is not None:
            raise first_error

    def mounted_plugins(self) -> list[str]:
        """Return currently mounted plugin names in mount order."""
        return list(self._mounted.keys())


def discover_entrypoint_plugins(group: str = "pyharness.plugins") -> list[HarnessPlugin]:
    """
    Discover third-party `HarnessPlugin` instances registered via Python package entry points
    (e.g. `[project.entry-points."pyharness.plugins"]`), safely skipping broken entries.
    """
    discovered: list[HarnessPlugin] = []
    try:
        eps = importlib.metadata.entry_points(group=group)
    except Exception as exc:
        logger.warning("Failed to query entry_points for group '%s': %s", group, exc)
        return discovered

    for ep in eps:
        try:
            loaded = ep.load()
            if isinstance(loaded, HarnessPlugin):
                discovered.append(loaded)
            elif isinstance(loaded, type) and issubclass(loaded, HarnessPlugin):
                discovered.append(loaded())
            elif callable(loaded):
                instance = loaded()
                if isinstance(instance, HarnessPlugin):
                    discovered.append(instance)
                else:
                    logger.warning(
                        "Entry point '%s' in group '%s' returned non-HarnessPlugin object (%s); skipping.",
                        ep.name,
                        group,
                        type(instance).__name__,
                    )
            else:
                logger.warning(
                    "Entry point '%s' in group '%s' resolved to unsupported object (%s); skipping.",
                    ep.name,
                    group,
                    type(loaded).__name__,
                )
        except Exception as exc:
            logger.warning(
                "Failed to load plugin entry point '%s' in group '%s': %s",
                getattr(ep, "name", repr(ep)),
                group,
                exc,
            )
    return discovered
