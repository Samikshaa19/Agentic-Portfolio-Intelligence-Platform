"""
Performance monitoring utilities for Streamlit UI.

Tracks page load times, API call latencies, and cache hit rates.
"""
import time
import streamlit as st
from typing import Optional, Dict, Any
from contextlib import contextmanager
from datetime import datetime


class PerformanceMonitor:
    """Track performance metrics across Streamlit sessions."""

    @staticmethod
    def init_session_metrics():
        """Initialize performance metrics in session state."""
        if "perf_metrics" not in st.session_state:
            st.session_state.perf_metrics = {
                "page_loads": [],
                "api_calls": [],
                "cache_hits": 0,
                "cache_misses": 0,
                "session_start": datetime.now(),
            }

    @staticmethod
    @contextmanager
    def track_operation(operation_name: str):
        """
        Context manager to track operation duration.

        Usage:
            with PerformanceMonitor.track_operation("load_company"):
                # ... expensive operation ...
                pass
        """
        PerformanceMonitor.init_session_metrics()
        start = time.time()
        try:
            yield
        finally:
            duration = time.time() - start
            PerformanceMonitor._record_metric(operation_name, duration)

    @staticmethod
    def _record_metric(operation_name: str, duration: float):
        """Record a performance metric."""
        metrics = st.session_state.perf_metrics

        if operation_name.startswith("api_"):
            metrics["api_calls"].append({
                "name": operation_name,
                "duration": duration,
                "timestamp": datetime.now(),
            })
        else:
            metrics["page_loads"].append({
                "name": operation_name,
                "duration": duration,
                "timestamp": datetime.now(),
            })

    @staticmethod
    def record_cache_hit():
        """Record a cache hit."""
        PerformanceMonitor.init_session_metrics()
        st.session_state.perf_metrics["cache_hits"] += 1

    @staticmethod
    def record_cache_miss():
        """Record a cache miss."""
        PerformanceMonitor.init_session_metrics()
        st.session_state.perf_metrics["cache_misses"] += 1

    @staticmethod
    def get_metrics() -> Dict[str, Any]:
        """Get current performance metrics."""
        PerformanceMonitor.init_session_metrics()
        return st.session_state.perf_metrics

    @staticmethod
    def display_metrics_sidebar():
        """Display performance metrics in sidebar (for debugging)."""
        if st.sidebar.checkbox("📊 Show Performance Metrics", value=False):
            metrics = PerformanceMonitor.get_metrics()

            st.sidebar.divider()
            st.sidebar.caption("**Performance Metrics**")

            # Session duration
            session_duration = (datetime.now() - metrics["session_start"]).total_seconds()
            st.sidebar.metric("Session Duration", f"{session_duration:.1f}s")

            # Cache stats
            total_cache = metrics["cache_hits"] + metrics["cache_misses"]
            hit_rate = (metrics["cache_hits"] / total_cache * 100) if total_cache > 0 else 0
            st.sidebar.metric("Cache Hit Rate", f"{hit_rate:.1f}%")

            # Recent operations
            if metrics["page_loads"]:
                st.sidebar.caption("**Recent Operations**")
                for load in metrics["page_loads"][-5:]:
                    st.sidebar.text(f"{load['name']}: {load['duration']:.2f}s")

            # API calls
            if metrics["api_calls"]:
                st.sidebar.caption("**Recent API Calls**")
                for call in metrics["api_calls"][-5:]:
                    st.sidebar.text(f"{call['name']}: {call['duration']:.2f}s")

    @staticmethod
    def clear_metrics():
        """Clear all performance metrics."""
        if "perf_metrics" in st.session_state:
            del st.session_state.perf_metrics


# Convenience function for tracking page loads
@contextmanager
def track_page_load(page_name: str):
    """Track page load time."""
    with PerformanceMonitor.track_operation(f"page_{page_name}"):
        yield


# Convenience function for tracking API calls
@contextmanager
def track_api_call(endpoint: str):
    """Track API call duration."""
    with PerformanceMonitor.track_operation(f"api_{endpoint}"):
        yield
