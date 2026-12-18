"""Agent selection interfaces. Remote inference is optional."""
from .seats import HumanSeat, LLMSeat, ScriptSeat, SeatPolicy, SolverSeat

__all__ = ["SeatPolicy", "ScriptSeat", "HumanSeat", "LLMSeat", "SolverSeat"]
