# SPDX-License-Identifier: GPL-3.0-or-later
# Ported from NegPy (https://github.com/marcinz606/NegPy, GPL-3.0-or-later, version 0.67.0, commit 04fb7a8): negpy/infrastructure/scanners/result.
# Changes for EFAS: the imports point inside photoeditor.features.scanning; nothing else.
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ScanResult:
    rgb: np.ndarray
    ir: np.ndarray | None
    dpi: int
    device_model: str
    ir_valid_mask: np.ndarray | None = None
    # Per-channel exposures the scan ran at, where the transport reports them.
    exposures: dict[str, int] | None = None
    # The ICC profile of the scanner data, where the transport gives one. The writer embeds it.
    icc_profile: bytes | None = None
