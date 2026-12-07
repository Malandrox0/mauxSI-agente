"""Windows Runtime da equipe PC - descoberta de capacidades locais."""
from .capability_model import (
    Capability,
    CapabilityReport,
    CapabilityStatus,
    DetectionError,
    SystemInfo,
)
from .active_probes import (
    WORKSPACE_WRITE_PROBE_MANIFEST,
    WORKSPACE_WRITE_PROBE_NAME,
    WORKSPACE_WRITE_PROBE_SPEC,
    register_workspace_write_probe,
    run_workspace_write_probe,
)
from .discovery import (
    SCHEMA_VERSION,
    WindowsRuntime,
    WindowsRuntimeDiscovery,
    discover_capabilities,
)
from .integration import (
    CAPABILITY_TOOL_MANIFEST,
    CAPABILITY_TOOL_NAME,
    CAPABILITY_TOOL_SPEC,
    CapabilityReportProvider,
    create_describe_capabilities_tool,
    register_describe_capabilities,
)
from .path_safety import (
    SAFE,
    UNSAFE,
    UNDETERMINED,
    PathSafetyChecker,
    PathSafetyResult,
)
from .probe_context import ProbeContext, default_context

__all__ = [
    "CAPABILITY_TOOL_MANIFEST",
    "CAPABILITY_TOOL_NAME",
    "CAPABILITY_TOOL_SPEC",
    "WORKSPACE_WRITE_PROBE_MANIFEST",
    "WORKSPACE_WRITE_PROBE_NAME",
    "WORKSPACE_WRITE_PROBE_SPEC",
    "register_workspace_write_probe",
    "run_workspace_write_probe",
    "CapabilityReportProvider",
    "create_describe_capabilities_tool",
    "register_describe_capabilities",
    "Capability",
    "CapabilityReport",
    "CapabilityStatus",
    "DetectionError",
    "SystemInfo",
    "ProbeContext",
    "SAFE",
    "UNSAFE",
    "UNDETERMINED",
    "PathSafetyChecker",
    "PathSafetyResult",
    "SCHEMA_VERSION",
    "WindowsRuntime",
    "WindowsRuntimeDiscovery",
    "default_context",
    "discover_capabilities",
]
