"""Agent selection interfaces. Remote inference is optional."""
from .seats import ExternalSeat, HumanSeat, LLMSeat, ScriptSeat, SeatPolicy, SolverSeat

__all__ = ["SeatPolicy", "ScriptSeat", "HumanSeat", "ExternalSeat", "LLMSeat", "SolverSeat"]
