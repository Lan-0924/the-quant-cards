"""Isolated Adapter bridging QuantCard 1H market data to the original Head & Shoulders detector.

This module preserves the original H&S detector and rolling window code without modification.
It safely handles imports (mocking mplfinance to prevent external dependency errors),
extracts contiguous price slices, converts to log prices, invokes find_hs_patterns,
and maps detected patterns into structured DataFrames with point-in-time timestamps.
"""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Sequence
from unittest.mock import MagicMock

# 1. Non-invasive mock of mplfinance for importing head_shoulders without modifying source
if "mplfinance" not in sys.modules:
    sys.modules["mplfinance"] = MagicMock()

# The upstream detector (neurotrader888/TechnicalAnalysisAutomation, MIT) is kept byte-identical
# in ./upstream/. It uses top-level imports (``from rolling_window import ...``), so its folder is
# put on sys.path instead of editing the upstream files.
UPSTREAM_DIR = Path(__file__).resolve().parent / "upstream"
if str(UPSTREAM_DIR) not in sys.path:
    sys.path.insert(0, str(UPSTREAM_DIR))

# Import the original, immutable baseline detector
from head_shoulders import HSPattern, find_hs_patterns, get_pattern_return  # noqa: E402  (re-exported)

import numpy as np
import pandas as pd

from shared.paths import DATA_DIR


@dataclass
class PatternRecord:
    """Rich structured record for a detected H&S or Inverse H&S pattern."""
    symbol: str
    pattern_type: str  # "HS" (bearish) or "IHS" (bullish)
    inverted: bool
    
    # Bar indices relative to symbol series
    start_i: int
    l_shoulder_i: int
    l_armpit_i: int
    head_i: int
    r_armpit_i: int
    r_shoulder_i: int
    break_i: int
    
    # Timestamps (point-in-time)
    start_time: pd.Timestamp
    l_shoulder_time: pd.Timestamp
    l_armpit_time: pd.Timestamp
    head_time: pd.Timestamp
    r_armpit_time: pd.Timestamp
    r_shoulder_time: pd.Timestamp
    break_time: pd.Timestamp
    
    # Actionable execution timestamp (with execution lag)
    actionable_time: Optional[pd.Timestamp]
    
    # Log prices (from detector)
    l_shoulder_log_p: float
    l_armpit_log_p: float
    head_log_p: float
    r_armpit_log_p: float
    r_shoulder_log_p: float
    break_log_p: float
    neck_start_log_p: float
    neck_end_log_p: float
    
    # Nominal prices (exp of log price)
    l_shoulder_price: float
    l_armpit_price: float
    head_price: float
    r_armpit_price: float
    r_shoulder_price: float
    break_price: float
    
    # Target / Stop prices in nominal terms
    stop_price: float
    target_price: float
    
    # Geometric metrics
    neck_slope: float
    head_width: int
    head_height: float
    pattern_r2: float
    
    # In-universe flag at breakout
    in_universe: bool = True


class QuantCardHSAdapter:
    """Adapter to run the baseline H&S detector across QuantCard market data."""

    def __init__(self, data_root: Optional[Path] = None):
        self.data_root = Path(data_root) if data_root else DATA_DIR
        self.matrix_dir = self.data_root / "cache" / "matrix"
        self._cached_matrices: Dict[str, pd.DataFrame] = {}
        self._universe_masks: Dict[str, pd.DataFrame] = {}

    def load_matrix(self, feature: str = "close", freq: str = "1h", method: str = "last") -> pd.DataFrame:
        """Load wide feature matrix from QuantCard cache."""
        key = f"{feature}__{freq}__{method}"
        if key not in self._cached_matrices:
            path = self.matrix_dir / f"{key}.parquet"
            if not path.exists():
                raise FileNotFoundError(f"Matrix file not found: {path}")
            df = pd.read_parquet(path)
            self._cached_matrices[key] = df
        return self._cached_matrices[key]

    def load_universe_mask(self, universe_id: str, index: pd.DatetimeIndex, columns: pd.Index) -> pd.DataFrame:
        """Load and align universe mask from membership table."""
        if universe_id not in self._universe_masks:
            m_path = self.matrix_dir / f"membership__{universe_id}.parquet"
            if not m_path.exists():
                raise FileNotFoundError(f"Membership file not found: {m_path}")
            m_df = pd.read_parquet(m_path)
            
            # Broadcast monthly membership to hourly index
            utc_index = index.tz_convert("UTC") if index.tz is not None else index.tz_localize("UTC")
            norm = utc_index.normalize()
            month_starts = norm - pd.to_timedelta(norm.day - 1, unit="D")
            
            reindexed_m = m_df.reindex(columns=columns, fill_value=False)
            aligned_mask = reindexed_m.reindex(index=month_starts, fill_value=False)
            aligned_mask.index = index
            self._universe_masks[universe_id] = aligned_mask.fillna(False).astype(bool)
            
        return self._universe_masks[universe_id]

    def detect_patterns_for_series(
        self,
        close_series: pd.Series,
        symbol: str,
        order: int = 6,
        early_find: bool = False,
        universe_mask_series: Optional[pd.Series] = None,
    ) -> List[PatternRecord]:
        """Run original H&S detector on a single clean price series.
        
        Args:
            close_series: Contiguous hourly close prices for one symbol.
            symbol: Symbol name.
            order: Rolling window order parameter (default: 6).
            early_find: Flag for early neckline confirmation (default: False).
            universe_mask_series: Optional boolean Series indicating membership.
            
        Returns:
            List of PatternRecord objects.
        """
        # Drop leading/trailing NaNs to obtain contiguous active period
        clean_s = close_series.dropna()
        if len(clean_s) < order * 4 + 10:
            return []
            
        timestamps = clean_s.index
        # Convert to log prices as expected by baseline
        log_prices = np.log(clean_s.to_numpy(dtype=np.float64))
        
        # Invoke original immutable detector
        hs_pats, ihs_pats = find_hs_patterns(log_prices, order=order, early_find=early_find)
        
        records: List[PatternRecord] = []
        for pat in hs_pats:
            rec = self._pattern_to_record(pat, symbol, timestamps, log_prices, is_inverted=False, universe_mask=universe_mask_series)
            if rec is not None:
                records.append(rec)
                
        for pat in ihs_pats:
            rec = self._pattern_to_record(pat, symbol, timestamps, log_prices, is_inverted=True, universe_mask=universe_mask_series)
            if rec is not None:
                records.append(rec)
                
        return records

    def _pattern_to_record(
        self,
        pat: HSPattern,
        symbol: str,
        timestamps: pd.DatetimeIndex,
        log_prices: np.ndarray,
        is_inverted: bool,
        universe_mask: Optional[pd.Series] = None,
    ) -> Optional[PatternRecord]:
        """Convert HSPattern instance into a documented PatternRecord."""
        n = len(timestamps)
        if pat.break_i >= n:
            return None
            
        break_time = timestamps[pat.break_i]
        # Actionable time: next bar
        actionable_time = timestamps[pat.break_i + 1] if pat.break_i + 1 < n else None
        
        in_univ = True
        if universe_mask is not None and break_time in universe_mask.index:
            in_univ = bool(universe_mask.loc[break_time])
            
        # Stop and target calculations in nominal price space
        # Original logic: stop at r_shoulder, TP at neck_end +/- head_height
        stop_p = np.exp(pat.r_shoulder_p)
        if is_inverted:
            target_p = np.exp(pat.neck_end + pat.head_height)
        else:
            target_p = np.exp(pat.neck_end - pat.head_height)
            
        return PatternRecord(
            symbol=symbol,
            pattern_type="IHS" if is_inverted else "HS",
            inverted=is_inverted,
            start_i=pat.start_i,
            l_shoulder_i=pat.l_shoulder,
            l_armpit_i=pat.l_armpit,
            head_i=pat.head,
            r_armpit_i=pat.r_armpit,
            r_shoulder_i=pat.r_shoulder,
            break_i=pat.break_i,
            start_time=timestamps[pat.start_i],
            l_shoulder_time=timestamps[pat.l_shoulder],
            l_armpit_time=timestamps[pat.l_armpit],
            head_time=timestamps[pat.head],
            r_armpit_time=timestamps[pat.r_armpit],
            r_shoulder_time=timestamps[pat.r_shoulder],
            break_time=break_time,
            actionable_time=actionable_time,
            l_shoulder_log_p=pat.l_shoulder_p,
            l_armpit_log_p=pat.l_armpit_p,
            head_log_p=pat.head_p,
            r_armpit_log_p=pat.r_armpit_p,
            r_shoulder_log_p=pat.r_shoulder_p,
            break_log_p=pat.break_p,
            neck_start_log_p=pat.neck_start,
            neck_end_log_p=pat.neck_end,
            l_shoulder_price=np.exp(pat.l_shoulder_p),
            l_armpit_price=np.exp(pat.l_armpit_p),
            head_price=np.exp(pat.head_p),
            r_armpit_price=np.exp(pat.r_armpit_p),
            r_shoulder_price=np.exp(pat.r_shoulder_p),
            break_price=np.exp(pat.break_p),
            stop_price=stop_p,
            target_price=target_p,
            neck_slope=pat.neck_slope,
            head_width=int(pat.head_width),
            head_height=float(pat.head_height),
            pattern_r2=float(pat.pattern_r2),
            in_universe=in_univ,
        )

    def detect_universe(
        self,
        symbols: Sequence[str],
        order: int = 6,
        early_find: bool = False,
        universe_id: Optional[str] = None,
    ) -> pd.DataFrame:
        """Run detector across multiple symbols and return patterns DataFrame."""
        close_df = self.load_matrix("close", freq="1h", method="last")
        avail_symbols = [s for s in symbols if s in close_df.columns]
        
        mask_df = None
        if universe_id:
            mask_df = self.load_universe_mask(universe_id, close_df.index, close_df.columns)
            
        all_records: List[PatternRecord] = []
        for s in avail_symbols:
            s_mask = mask_df[s] if mask_df is not None and s in mask_df.columns else None
            records = self.detect_patterns_for_series(
                close_df[s], symbol=s, order=order, early_find=early_find, universe_mask_series=s_mask
            )
            all_records.extend(records)
            
        if not all_records:
            return pd.DataFrame()
            
        records_df = pd.DataFrame([asdict(r) for r in all_records])
        records_df = records_df.sort_values(by=["break_time", "symbol"]).reset_index(drop=True)
        return records_df
