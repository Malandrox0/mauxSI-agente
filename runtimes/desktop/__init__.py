"""Windows Runtime da equipe PC - descoberta de capacidades locais."""
from .capability_model import (
    Capability,
    CapabilityReport,
    CapabilityStatus,
    DetectionError,
    SystemInfo,
)
from .discovery import (
    SCHEMA_VERSION,
    WindowsRuntime,
    WindowsRuntimeDiscovery,
    discover_capabilities,
)
from .probe_context import ProbeContext, default_context

__all__ = [
    "Capability",
    "CapabilityReport",
    "CapabilityStatus",
    "DetectionError",
    "SystemInfo",
    "ProbeContext",
    "SCHEMA_VERSION",
    "WindowsRuntime",
    "WindowsRuntimeDiscovery",
    "default_context",
    "discover_capabilities",
]
