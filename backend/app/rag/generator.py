from typing import AsyncGenerator, List, Dict, Any, Optional
import httpx
import json
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class ModelServiceError(RuntimeError):
    """模型服务调用失败（Key 无效、额度不足、网络不可达等）

    注意：这类错误必须显式暴露给用户，不能静默降级成 mock 回答——
    否则用户会看到一句"知识库中未找到相关依据"，误以为是知识库缺内容。
    """


class LLMGenerator:
    """LLM 生成器，支持 Ollama、OpenAI 兼容 API 和模拟模式"""

    def __init__(
        self,
        base_url: str = None,
        model: str = None,
        api_key: str = None,
        temperature: float = None,
        max_tokens: int = None,
        top_p: float = None,
        mock: bool = False,
    ):
        self.base_url = (base_url or settings.model_base_url).rstrip("/")
        self.model = model or settings.llm_model
        self.api_key = api_key or settings.model_api_key
        self.temperature = temperature if temperature is not None else settings.llm_temperature
        self.max_tokens = max_tokens or settings.llm_max_tokens
        self.top_p = top_p if top_p is not None else settings.llm_top_p
        self.mock = mock or getattr(settings, "llm_mock", False)

    def _create_client(self):
        return httpx.AsyncClient(timeout=120.0)

    @retry(
        wait=wait_exponential(multiplier=1, min=1, max=10),
        stop=stop_after_attempt(3),
    )
    async def _generate_ollama(
        self, messages: List[Dict[str, str]], stream: bool = False
    ) -> AsyncGenerator[str, None]:
        """Ollama Chat API"""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
                "top_p": self.top_p,
            },
        }

        client = self._create_client()
        try:
            if stream:
                async with client.stream(
                    "POST", f"{self.base_url}/api/chat", json=payload
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line.strip():
                            try:
                                data = json.loads(line)
                                if "message" in data and "content" in data["message"]:
                                    yield data["message"]["content"]
                                if data.get("done", False):
                                    break
                            except json.JSONDecodeError:
                                continue
            else:
                response = await client.post(
                    f"{self.base_url}/api/chat", json=payload
                )
                response.raise_for_status()
                data = response.json()
                yield data.get("message", {}).get("content", "")
        finally:
            await client.aclose()

    @retry(
        wait=wait_exponential(multiplier=1, min=1, max=10),
        stop=stop_after_attempt(3),
    )
    async def _generate_openai(
        self, messages: List[Dict[str, str]], stream: bool = False
    ) -> AsyncGenerator[str, None]:
        """OpenAI 兼容 Chat API"""
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
        }

        client = self._create_client()
        try:
            if stream:
                async with client.stream(
                    "POST", f"{self.base_url}/chat/completions", headers=headers, json=payload
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data_str = line[6:]
                            if data_str.strip() == "[DONE]":
                                break
                            try:
                                data = json.loads(data_str)
                                choices = data.get("choices", [])
                                if choices and "delta" in choices[0]:
                                    content = choices[0]["delta"].get("content", "")
                                    if content:
                                        yield content
                            except json.JSONDecodeError:
                                continue
            else:
                response = await client.post(
                    f"{self.base_url}/chat/completions", headers=headers, json=payload
                )
                response.raise_for_status()
                data = response.json()
                choices = data.get("choices", [])
                if choices:
                    yield choices[0].get("message", {}).get("content", "")
        finally:
            await client.aclose()

    async def _generate_mock(self, messages: List[Dict[str, str]], stream: bool = False) -> AsyncGenerator[str, None]:
        """模拟生成（用于测试）"""
        # 简单的模拟回答
        user_msg = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        
        if "知识库中未找到相关依据" in user_msg or "没有相关" in user_msg:
            response = "知识库中未找到相关依据，无法确认该问题的答案。"
        else:
            response = "根据知识库内容，回答如下：这是一个基于提供的文档内容生成的模拟回答。"
        
        if stream:
            # 模拟流式输出
            import asyncio
            for i in range(0, len(response), 10):
                yield response[i:i+10]
                await asyncio.sleep(0.05)
        else:
            yield response

    @staticmethod
    def _describe_error(exc: Exception) -> str:
        """把底层异常翻译成用户能看懂的一句话"""
        from tenacity import RetryError

        if isinstance(exc, RetryError) and exc.last_attempt is not None:
            inner = exc.last_attempt.exception()
            if inner is not None:
                exc = inner

        if isinstance(exc, httpx.HTTPStatusError):
            code = exc.response.status_code
            if code in (401, 403):
                return "API Key 无效或无权限，请在「设置」中检查你的 API Key"
            if code == 429:
                return "请求被限流或账户额度不足，请稍后重试或检查账户余额"
            return f"模型服务返回 HTTP {code}"
        if isinstance(exc, httpx.ConnectError):
            return "无法连接模型服务，请检查接口地址与网络"
        if isinstance(exc, httpx.TimeoutException):
            return "模型服务响应超时，请稍后重试"
        return f"模型服务调用失败（{type(exc).__name__}）"

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        stream: bool = False,
    ) -> AsyncGenerator[str, None]:
        """
        生成回答

        明确的 mock 模式（LLM_MOCK=true）才使用模拟回答；真实调用失败时抛出
        ``ModelServiceError``，由上层转成用户可见的错误提示。
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        if self.mock:
            async for chunk in self._generate_mock(messages, stream):
                yield chunk
            return

        try:
            if settings.model_service_type == "ollama":
                async for chunk in self._generate_ollama(messages, stream):
                    yield chunk
            else:
                async for chunk in self._generate_openai(messages, stream):
                    yield chunk
        except Exception as e:
            logger.error(f"LLM 生成失败: {type(e).__name__}: {e}")
            raise ModelServiceError(self._describe_error(e)) from e

    async def generate_non_stream(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """非流式生成，返回完整回答"""
        full_response = []
        async for chunk in self.generate(system_prompt, user_prompt, stream=False):
            full_response.append(chunk)
        return "".join(full_response)

    async def close(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass