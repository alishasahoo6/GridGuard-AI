"""GridGuard AI — Navigation Constants and Operational Domain Mappings.

Phase 9.2: Three-Domain Navigation Hierarchy.
"""

from typing import Dict, List

# Primary Operational Destinations
DEST_DOSSIER = "Consumer Investigation Dossier"
DEST_ENERGY_ACCOUNTING = "Grid Energy Accounting"
DEST_STREAMING = "Virtual IoT Streaming Monitor"
DEST_FP_AUDIT = "False-Positive & Dispatch Audit"
DEST_MODEL_BENCHMARK = "Model Performance Benchmark"
DEST_DATA_HEALTH = "System Architecture & Data Health"
DEST_EXPORTS = "Operational Export Archive"

NAVIGATION_DESTINATIONS: List[str] = [
    DEST_DOSSIER,
    DEST_ENERGY_ACCOUNTING,
    DEST_STREAMING,
    DEST_FP_AUDIT,
    DEST_MODEL_BENCHMARK,
    DEST_DATA_HEALTH,
    DEST_EXPORTS,
]

DOMAIN_OPERATIONS = "GRID OPERATIONS & DISPATCH"
DOMAIN_ANALYTICS = "ANALYTICS & BENCHMARKING"
DOMAIN_GOVERNANCE = "GOVERNANCE & INFRASTRUCTURE"

DOMAIN_MAPPINGS: Dict[str, List[str]] = {
    DOMAIN_OPERATIONS: [
        DEST_DOSSIER,
        DEST_ENERGY_ACCOUNTING,
        DEST_STREAMING,
    ],
    DOMAIN_ANALYTICS: [
        DEST_FP_AUDIT,
        DEST_MODEL_BENCHMARK,
    ],
    DOMAIN_GOVERNANCE: [
        DEST_DATA_HEALTH,
        DEST_EXPORTS,
    ],
}

DESTINATION_TO_DOMAIN: Dict[str, str] = {
    dest: domain
    for domain, destinations in DOMAIN_MAPPINGS.items()
    for dest in destinations
}

