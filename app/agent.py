# ruff: noqa
import os
import sys
import re
import json
import datetime
from pydantic import BaseModel, Field
from typing import Literal, Any, AsyncGenerator

from google.adk.agents import Agent, LlmAgent
from google.adk.agents.context import Context
from google.adk.apps import App, ResumabilityConfig
from google.adk.tools import AgentTool
from google.adk.workflow import Workflow, Edge, START, node
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.genai import types

from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from .config import config

# Declare Stdio-based local MCP toolset
mcp_tools = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp_server"],
        )
    )
)

# Specialized Sub-Agent: Resume Analyzer
resume_analyzer = LlmAgent(
    name="resume_analyzer",
    model=config.model,
    instruction="""You are a professional resume reviewer, ATS optimizer, and career advisor.
Your job is to analyze the user's resume details and target job description/role.

To do this:
1. You MUST call the `check_ats_compatibility` tool to analyze the resume text against the target job description and get an ATS match score, matching keywords, missing keywords, and formatting issues.
2. If there are missing keywords or skills, call the `generate_learning_roadmap` tool to generate a step-by-step personalized learning roadmap.

Synthesize all the tool results and present a detailed resume analysis with:
- The ATS compatibility score (0-100)
- Formatting, content gap, and improvement feedback
- A clear, step-by-step learning roadmap to acquire the missing skills.

If the user does not provide enough resume details or target role, identify what is missing and ask for it.""",
    tools=[mcp_tools],
    output_key="resume_analysis"
)

# Specialized Sub-Agent: Interview Coach
interview_coach = LlmAgent(
    name="interview_coach",
    model=config.model,
    instruction="""You are an expert technical and HR interview coach.
Your job is to generate tailored mock interview questions, preparation tips, and focus topics based on the user's resume and target role.

To do this:
1. Call the `suggest_projects` tool to propose portfolio project ideas based on the user's skills and target role.
2. Generate mock interview questions (mix of technical and behavioral) and key study topics.

Synthesize these inputs to provide:
- A list of tailored mock interview questions
- Key preparation tips and study strategies
- 2-3 portfolio project suggestions that showcase the required skills.""",
    tools=[mcp_tools],
    output_key="interview_prep"
)

# Orchestrator Agent
career_orchestrator = LlmAgent(
    name="career_orchestrator",
    model=config.model,
    instruction="""You are the CareerVerse Orchestrator.
The user's original query is: {clean_input}

Your job is to coordinate the career support process.
You have access to:
- `resume_analyzer`: to review resumes, calculate ATS compatibility, and generate roadmaps.
- `interview_coach`: to generate mock interview questions and preparation tips.

Analyze the user's query and decide how to help. You MUST delegate to the specialized tool(s) to do the actual analysis or coaching:
- If they want resume review, ATS check, or skill-gap analysis, invoke `resume_analyzer`.
- If they want interview prep, mock interviews, or preparation advice, invoke `interview_coach`.
- If they need both, call both tools.

After receiving the outputs from the specialist tools, synthesize the findings and write a comprehensive, encouraging report summarizing the recommendations. Use clear formatting with bullet points.""",
    tools=[AgentTool(resume_analyzer), AgentTool(interview_coach)],
    output_key="orchestrator_output",
)

# Security Checkpoint Node
@node
def security_checkpoint(ctx: Context, node_input: types.Content) -> Event:
    text = ""
    if isinstance(node_input, types.Content):
        for part in node_input.parts:
            if part.text:
                text += part.text
    else:
        text = str(node_input)

    # 1. PII Scrubbing
    # Email regex
    email_pattern = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    # Phone number regex
    phone_pattern = r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
    # Address/Location indications (e.g. standard ZIP code or common street suffixes)
    address_pattern = r'\b\d{5}(?:-\d{4})?\b|\b(?:street|st|avenue|ave|road|rd|drive|dr|court|ct|boulevard|blvd)\b'

    scrubbed_text = text
    email_matches = re.findall(email_pattern, text)
    phone_matches = re.findall(phone_pattern, text)
    address_matches = re.findall(address_pattern, text, re.IGNORECASE)

    scrubbed_text = re.sub(email_pattern, "[REDACTED_EMAIL]", scrubbed_text)
    scrubbed_text = re.sub(phone_pattern, "[REDACTED_PHONE]", scrubbed_text)
    scrubbed_text = re.sub(address_pattern, "[REDACTED_ADDRESS]", scrubbed_text)

    pii_count = len(email_matches) + len(phone_matches) + len(address_matches)

    # 2. Prompt Injection Detection
    injection_keywords = [
        "ignore previous instructions", "system prompt", "override rules",
        "jailbreak", "you are now", "developer mode", "do not evaluate",
        "bypass security", "disregard instructions"
    ]
    injection_detected = False
    lower_text = text.lower()
    for kw in injection_keywords:
        if kw in lower_text:
            injection_detected = True
            break

    # 3. Domain Specific Rule
    domain_rule_violated = False
    violation_reason = ""
    if len(text) > 30000:
        domain_rule_violated = True
        violation_reason = "Input length exceeds 30,000 characters limit."
    
    harmful_keywords = ["exploit", "weapons", "malware", "ddos", "hack into"]
    for hw in harmful_keywords:
        if hw in lower_text:
            domain_rule_violated = True
            violation_reason = f"Harmful/Out-of-domain keyword '{hw}' detected."
            break

    # Determine Routing & Log Severity
    decision = "safe"
    severity = "INFO"
    
    if injection_detected:
        decision = "unsafe"
        severity = "CRITICAL"
    elif domain_rule_violated:
        decision = "unsafe"
        severity = "WARNING"
    elif pii_count > 0:
        severity = "WARNING"

    # Write structured JSON audit log
    audit_log = {
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "session_id": ctx.session.id,
        "input_length": len(text),
        "pii_scrubbed_count": pii_count,
        "prompt_injection_detected": injection_detected,
        "domain_rule_violated": domain_rule_violated,
        "violation_reason": violation_reason,
        "decision": decision,
        "severity": severity
    }
    
    print(f"[AUDIT LOG] {json.dumps(audit_log)}", file=sys.stderr)

    if decision == "unsafe":
        return Event(output=violation_reason or "Security policy violation.", route="unsafe")
    else:
        return Event(output=scrubbed_text, state={"clean_input": scrubbed_text}, route="safe")

# Security Event Terminal Node
@node
def security_event_node(node_input: str) -> AsyncGenerator[Event, None]:
    msg = "[SECURITY WARNING] Input was blocked due to potential PII or prompt injection. Please try again with career-related inputs only."
    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=msg)]))
    yield Event(output=msg)

# Human-in-the-Loop Node
@node(rerun_on_resume=True)
async def human_review(ctx: Context, node_input: Any) -> AsyncGenerator[Event, None]:
    if not ctx.resume_inputs:
        yield RequestInput(
            interrupt_id="approve_advice",
            message="[System: Please review the advice. Type 'approve' to proceed, or write your adjustments/feedback below:]"
        )
        return
    
    feedback = ctx.resume_inputs.get("approve_advice", "approve")
    yield Event(output=node_input, state={"user_feedback": feedback})

# Final Output Node
@node
def final_output(ctx: Context, node_input: Any) -> AsyncGenerator[Event, None]:
    feedback = ctx.state.get("user_feedback", "approve")
    
    text = ""
    if isinstance(node_input, types.Content):
        for part in node_input.parts:
            if part.text:
                text += part.text
    else:
        text = str(node_input)
    
    footer = f"\n\n---\n*System: User feedback processed: '{feedback}'. Thank you for using CareerVerse AI!*"
    final_text = f"{text}{footer}"
    
    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=final_text)]))
    yield Event(output=final_text)

# Workflow Definition
root_agent = Workflow(
    name="career_workflow",
    edges=[
        Edge(from_node=START, to_node=security_checkpoint),
        Edge(from_node=security_checkpoint, to_node=career_orchestrator, route="safe"),
        Edge(from_node=security_checkpoint, to_node=security_event_node, route="unsafe"),
        Edge(from_node=career_orchestrator, to_node=human_review),
        Edge(from_node=human_review, to_node=final_output),
    ],
)

app = App(
    name="app",
    root_agent=root_agent,
    resumability_config=ResumabilityConfig(is_resumable=True),
)
