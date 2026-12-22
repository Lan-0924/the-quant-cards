"""PattCards market-data loader over the shared 1H matrix cache (``research_data/cache/matrix``).

Provides efficient, cached loading of wide OHLCV matrices, universe memberships,
and slice retrieval for candidate windows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple, Sequence
import numpy as np
import pandas as pd


from shared.paths import DATA_DIR


class MarketDataLoader:
    """Manages cached access to wide OHLCV matrices and universe memberships."""
    
    def __init__(self, data_root: Optional[Path] = None):
        self.data_root = Path(data_root) if data_root else DATA_DIR
        self.matrix_dir = self.data_root / "cache" / "matrix"
        if not self.matrix_dir.exists():
            raise FileNotFoundError(f"QuantCard matrix directory not found: {self.matrix_dir}")
            
        self._matrix_cache: Dict[str, pd.DataFrame] = {}
        self._universe_mask_cache: Dict[str, pd.DataFrame] = {}
        
    def load_matrix(self, feature: str = "close", freq: str = "1h", method: str = "last") -> pd.DataFrame:
        """Loads a wide feature matrix (e.g., 'close', 'open', 'high', 'low', 'volume')."""
        key = f"{feature}__{freq}__{method}"
        if key not in self._matrix_cache:
            path = self.matrix_dir / f"{key}.parquet"
            if not path.exists():
                raise FileNotFoundError(f"Matrix file not found: {path}")
            df = pd.read_parquet(path)
            # Ensure UTC timezone index
            if df.index.tz is None:
                df.index = df.index.tz_localize("UTC")
            else:
                df.index = df.index.tz_convert("UTC")
            self._matrix_cache[key] = df
        return self._matrix_cache[key]
        
    def load_ohlcv(self) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Loads all 5 core OHLCV wide matrices."""
        o_mat = self.load_matrix("open")
        h_mat = self.load_matrix("high")
        l_mat = self.load_matrix("low")
        c_mat = self.load_matrix("close")
        v_mat = self.load_matrix("volume")
        return o_mat, h_mat, l_mat, c_mat, v_mat
        
    def load_universe_membership(self, universe_name: str = "Universe20") -> pd.DataFrame:
        """Loads monthly universe membership and aligns to hourly DatetimeIndex."""
        u_id = f"{universe_name}_2021-2026"
        if u_id not in self._universe_mask_cache:
            path = self.matrix_dir / f"membership__{u_id}.parquet"
            if not path.exists():
                raise FileNotFoundError(f"Membership file not found: {path}")
            m_df = pd.read_parquet(path)
            
            c_mat = self.load_matrix("close")
            utc_idx = c_mat.index
            norm = utc_idx.normalize()
            month_starts = norm - pd.to_timedelta(norm.day - 1, unit="D")
            
            reindexed_m = m_df.reindex(columns=c_mat.columns, fill_value=False)
            aligned = reindexed_m.reindex(index=month_starts, fill_value=False)
            aligned.index = utc_idx
            self._universe_mask_cache[u_id] = aligned.fillna(False).astype(bool)
            
        return self._universe_mask_cache[u_id]
        
    def get_symbol_series(
        self,
        symbol: str,
        o_mat: pd.DataFrame,
        h_mat: pd.DataFrame,
        l_mat: pd.DataFrame,
        c_mat: pd.DataFrame,
        v_mat: Optional[pd.DataFrame] = None,
    ) -> Optional[pd.DataFrame]:
        """Extracts a clean, aligned OHLCV DataFrame for a single symbol."""
        if symbol not in c_mat.columns:
            return None
        c_s = c_mat[symbol].dropna()
        if len(c_s) == 0:
            return None
        idx = c_s.index
        o_s = o_mat[symbol].reindex(idx)
        h_s = h_mat[symbol].reindex(idx)
        l_s = l_mat[symbol].reindex(idx)
        v_s = v_mat[symbol].reindex(idx) if v_mat is not None and symbol in v_mat.columns else pd.Series(0.0, index=idx)
        
        df = pd.DataFrame({
            "open": o_s,
            "high": h_s,
            "low": l_s,
            "close": c_s,
            "volume": v_s,
        }).dropna()
        return df
