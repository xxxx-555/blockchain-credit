"""LangGraph 编排：guard（越界检测）-> agent（ChatOpenAI + bind_tools）
-> tools（ToolNode）-> 回到 agent，直到模型不再调用工具。

stream_chat 把图运行过程翻译成 SSE 事件 dict：
token / tool_call / tool_result / structured / refusal / error / done。
"""
import json
import logging
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from .guard import check_refusal
from .tools import make_tools

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "你是商业银行信贷业务助手，只回答与贷款申请、审批、还款、信用风险、"
    "链上存证校验相关的问题。用中文回答，简洁准确。"
    "涉及具体贷款数据时必须调用工具查询，不得编造数字；"
    "工具返回 error 时如实转告用户，不要绕过权限。"
)

NO_LLM_KEY_MSG = (
    "智能体未配置大模型：请在 backend/.env 中设置 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL 后重启后端。"
    "在配置完成前，我无法回答这个问题（不会用假回答代替）。"
)

_STRUCTURED_KINDS = {
    "calculate_repayment": "repayment_plan",
    "assess_risk": "risk_assessment",
}


class AgentState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    refusal: str | None
    error: str | None


def build_graph(current_user, session_factory, chain, settings):
    tools = make_tools(current_user, session_factory, chain)

    def guard_node(state: AgentState) -> dict:
        last_human = next(
            (m for m in reversed(state["messages"]) if isinstance(m, HumanMessage)), None
        )
        refusal = check_refusal(last_human.content if last_human else "")
        return {"refusal": refusal}

    async def agent_node(state: AgentState) -> dict:
        if not settings.llm_api_key:
            return {"error": NO_LLM_KEY_MSG}
        from langchain_openai import ChatOpenAI

        model = ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            streaming=True,
        ).bind_tools(tools)
        messages = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        response = await model.ainvoke(messages)
        return {"messages": [response]}

    def after_guard(state: AgentState) -> str:
        return END if state.get("refusal") else "agent"

    def after_agent(state: AgentState) -> str:
        if state.get("error"):
            return END
        last = state["messages"][-1] if state["messages"] else None
        if isinstance(last, AIMessage) and last.tool_calls:
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("guard", guard_node)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "guard")
    graph.add_conditional_edges("guard", after_guard, {"agent": "agent", END: END})
    graph.add_conditional_edges("agent", after_agent, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile()


def _parse_tool_result(content):
    if isinstance(content, str):
        try:
            return json.loads(content)
        except ValueError:
            return content
    return content


async def stream_chat(message: str, current_user, session_factory, chain, settings):
    """异步生成 SSE 事件 dict，最后必发 done。"""
    graph = build_graph(current_user, session_factory, chain, settings)
    initial = {"messages": [HumanMessage(content=message)], "refusal": None, "error": None}
    try:
        async for mode, chunk in graph.astream(initial, stream_mode=["messages", "updates"]):
            if mode == "messages":
                msg, metadata = chunk
                # 只转发 agent 节点的流式文本片段
                if metadata.get("langgraph_node") == "agent" and isinstance(msg.content, str) and msg.content:
                    yield {"type": "token", "content": msg.content}
            elif mode == "updates":
                for node, output in chunk.items():
                    if not isinstance(output, dict):
                        continue
                    if node == "guard" and output.get("refusal"):
                        yield {"type": "refusal", "content": output["refusal"]}
                    elif node == "agent":
                        if output.get("error"):
                            yield {"type": "error", "content": output["error"]}
                        for msg in output.get("messages", []):
                            for call in getattr(msg, "tool_calls", None) or []:
                                yield {"type": "tool_call", "name": call["name"],
                                       "args": call.get("args", {})}
                    elif node == "tools":
                        for msg in output.get("messages", []):
                            if not isinstance(msg, ToolMessage):
                                continue
                            result = _parse_tool_result(msg.content)
                            yield {"type": "tool_result", "name": msg.name, "result": result}
                            kind = _STRUCTURED_KINDS.get(msg.name)
                            if kind and isinstance(result, dict) and "error" not in result:
                                yield {"type": "structured", "kind": kind, "data": result}
    except Exception as exc:  # 模型服务异常等：发 error 事件，不伪造回答
        logger.exception("智能体对话失败")
        yield {"type": "error", "content": f"智能体调用失败：{exc}"}
    yield {"type": "done"}
