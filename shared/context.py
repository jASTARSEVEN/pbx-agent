"""
Shared Call Context for Agent Handoffs

This module provides a CallContext dataclass that maintains state across agent handoffs,
preventing context loss and reducing the need for large instruction prompts.
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from datetime import datetime


@dataclass
class CallContext:
    """Shared context that persists across agent handoffs.
    
    This object is passed between agents to maintain conversation state,
    preventing the need to re-ask for information and keeping LLM prompts minimal.
    """
    
    caller_phone: str = "Unknown"
    caller_name: Optional[str] = None
    caller_company: Optional[str] = None
    
    current_ticket_number: Optional[str] = None
    last_ticket_created: Optional[str] = None
    tickets_discussed: List[str] = field(default_factory=list)
    
    departments_offered: List[str] = field(default_factory=list)
    tasks_completed: List[str] = field(default_factory=list)
    
    call_start_time: datetime = field(default_factory=datetime.now)
    handoff_count: int = 0
    current_agent: str = "coordinator"
    routing_intent: Optional[str] = None
    
    metadata: Dict[str, Any] = field(default_factory=dict)
    key_points: List[str] = field(default_factory=list)

    def update_activity(self):
        """Update last activity timestamp."""
        self.last_activity = datetime.now()

    def add_key_point(self, point: str):
        """Add a key conversation point for handoff context."""
        self.key_points.append(point)
        self.update_activity()

    def set_routing_intent(self, intent: str):
        """Set the routing intent for auto-transfer."""
        self.routing_intent = intent

    def add_task(self, task: str):
        """Track a completed task."""
        self.tasks_completed.append(task)
    
    def set_current_ticket(self, ticket_number: str):
        """Set and track the current ticket being discussed."""
        self.current_ticket_number = ticket_number
        if ticket_number not in self.tickets_discussed:
            self.tickets_discussed.append(ticket_number)
    
    def set_caller_info(self, name: Optional[str] = None, company: Optional[str] = None):
        """Update caller information."""
        if name:
            self.caller_name = name
        if company:
            self.caller_company = company
    
    def record_handoff(self, to_agent: str):
        """Record an agent handoff."""
        self.handoff_count += 1
        self.current_agent = to_agent
    
    def get_context_summary(self) -> str:
        """Get a brief summary of the call context for logging."""
        summary = f"Caller: {self.caller_name or 'Unknown'}"
        if self.current_ticket_number:
            summary += f", Ticket: {self.current_ticket_number}"
        if self.tasks_completed:
            summary += f", Tasks: {len(self.tasks_completed)}"
        summary += f", Handoffs: {self.handoff_count}"
        return summary
    
    def get_caller_greeting(self) -> str:
        """Get appropriate greeting based on context."""
        if self.caller_name:
            return f"{self.caller_name}"
        return "caller"

