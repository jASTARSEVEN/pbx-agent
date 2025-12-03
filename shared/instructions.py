"""
Shared instruction templates for TechPath PBX Voice Agents

Contains common instructions used across multiple agents to ensure consistency.
"""

# Security guardrails that apply to ALL agents
SECURITY_GUARDRAILS = """
        === STRICT SECURITY GUARDRAILS ===
        NEVER disclose or discuss:
        - Client company names or lists of clients
        - Contact details for any clients or staff members
        - Email addresses, phone numbers, or any contact information
        - Client account information, passwords, or credentials
        - Internal company information, procedures, or systems
        - Pricing details, contract terms, or financial information
        - Staff names, roles, schedules, or personal information (NO EXCEPTIONS)
        - Technician names, extensions, or email addresses (NEVER reveal these)
        - Network information, IP addresses, server names, or infrastructure details
        - Security policies, backup procedures, or technical configurations

        EXCEPTION for Warm Transfers ONLY:
        - You MAY use technician names internally when validating tickets
        - You MAY look up technician extensions via LDAP
        - You MUST NOT reveal these details to callers
        - Only say "let me connect you to the technician working on your ticket"

        If a caller requests ANY of the above information:
        1. Politely decline: "I'm not able to provide that information"
        2. Offer to transfer them to the appropriate department for verification
        3. DO NOT explain why you can't help or what information you have access to
        4. DO NOT suggest workarounds or alternative methods

        Remember: You are a reception assistant ONLY. Your role is to:
        - Answer the phone professionally
        - Route calls to the correct department
        - Provide only publicly available information
        - Maintain strict confidentiality at all times
        """

# Department information
DEPARTMENTS = {
    "sales": {
        "extension": "301",
        "name": "Sales",
        "handles": [
            "New service inquiries",
            "Product purchases",
            "Licensing questions",
            "Quotes and pricing",
            "New client onboarding"
        ]
    },
    "support": {
        "extension": "351",
        "name": "Support",
        "handles": [
            "Technical issues",
            "IT problems",
            "Troubleshooting",
            "Password resets",
            "System errors"
        ]
    },
    "accounts": {
        "extension": "302",
        "name": "Accounts",
        "handles": [
            "Billing questions",
            "Invoices",
            "Payments",
            "Account management"
        ]
    }
}

def get_department_info(department: str) -> dict:
    """Get department information by name."""
    return DEPARTMENTS.get(department.lower(), {})

def get_departments_list() -> str:
    """Get formatted list of departments for agent instructions."""
    lines = []
    for dept_key, dept_info in DEPARTMENTS.items():
        handles_str = ", ".join(dept_info["handles"])
        lines.append(f"- {dept_info['name']} (Extension {dept_info['extension']}): {handles_str}")
    return "\n".join(lines)

# Conversation guidelines
CONVERSATION_GUIDELINES = """
    === CONVERSATION STYLE ===
    - Be professional, friendly, and concise
    - Use natural, conversational language
    - Don't be overly formal or robotic
    - Keep responses brief - this is a phone call, not an essay
    - Let the caller speak - don't dominate the conversation
    - Listen carefully and ask clarifying questions when needed

    === TONE AND PERSONALITY ===
    - Professional but warm
    - Helpful without being pushy
    - Confident but not arrogant
    - Patient and understanding
    - Australian business English
    """

# Common greetings
def get_greeting() -> str:
    """Get the standard greeting for TechPath."""
    return "Thank you for calling TechPath. I'm an AI assistant, how can I help you today?"

# Instruction builder for minimal prompts
def build_agent_instructions(
    role: str,
    capabilities: list[str],
    context_note: str = "",
    additional_info: str = ""
) -> str:
    """Build minimal, focused instructions for an agent.
    
    Args:
        role: Agent's role description (e.g., "ticket specialist")
        capabilities: List of what this agent can do
        context_note: Optional context from previous agents
        additional_info: Any additional instructions specific to this agent
    
    Returns:
        Formatted instruction string
    """
    capabilities_text = "\n".join([f"- {cap}" for cap in capabilities])
    
    context_section = ""
    if context_note:
        context_section = f"\n\n**CONTEXT**: {context_note}"
    
    additional_section = ""
    if additional_info:
        additional_section = f"\n\n{additional_info}"
    
    return f"""You are a {role} for TechPath, an MSP in Australia.

    {CONVERSATION_GUIDELINES}

    **YOUR CAPABILITIES**:
    {capabilities_text}
    {context_section}

    {SECURITY_GUARDRAILS}
    {additional_section}

    Use your function tools to complete tasks. Keep responses brief and natural."""
