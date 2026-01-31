"""
LLM-powered Docker image and command suggester for job workloads.
Uses the job's userInput, env_types, and instance configuration to suggest relevant Docker images.
Supports multiple environments (e.g. nodejs and bun) - returns one workload per env.
"""
from typing import List, Optional
import re
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.messages import SystemMessage, HumanMessage

from .config import config

# Canonical Docker images for each env type (used when env_type is known - NEVER use ubuntu for workload)
ENV_TYPE_TO_DOCKER: dict[str, tuple[str, str]] = {
    "nodejs": ("node:20-alpine", "node -e \"console.log('Node.js', process.version)\""),
    "node": ("node:20-alpine", "node -e \"console.log('Node.js', process.version)\""),
    "bun": ("oven/bun:1-alpine", "bun --version"),
    "pytorch": ("pytorch/pytorch:2.1.0-cuda12.1-cudnn8-runtime", "python -c \"import torch; print('PyTorch:', torch.__version__)\""),
    "torch": ("pytorch/pytorch:2.1.0-cuda12.1-cudnn8-runtime", "python -c \"import torch; print('PyTorch:', torch.__version__)\""),
    "tensorflow": ("tensorflow/tensorflow:2.15.0", "python -c \"import tensorflow as tf; print('TensorFlow:', tf.__version__)\""),
    "tf": ("tensorflow/tensorflow:2.15.0", "python -c \"import tensorflow as tf; print('TensorFlow:', tf.__version__)\""),
    "python": ("python:3.11-slim", "python -c \"print('Python', __import__('sys').version)\""),
    "rust": ("rust:1.75-alpine", "rustc --version"),
    "go": ("golang:1.21-alpine", "go version"),
    "golang": ("golang:1.21-alpine", "go version"),
    "java": ("eclipse-temurin:21-jre-alpine", "java -version"),
}
# CPU variants for GPU envs when instance is CPU-only
ENV_TYPE_TO_DOCKER_CPU: dict[str, tuple[str, str]] = {
    "pytorch": ("pytorch/pytorch:2.1.0-cpu", "python -c \"import torch; print('PyTorch:', torch.__version__)\""),
    "torch": ("pytorch/pytorch:2.1.0-cpu", "python -c \"import torch; print('PyTorch:', torch.__version__)\""),
    "tensorflow": ("tensorflow/tensorflow:2.15.0", "python -c \"import tensorflow as tf; print('TensorFlow:', tf.__version__)\""),
    "tf": ("tensorflow/tensorflow:2.15.0", "python -c \"import tensorflow as tf; print('TensorFlow:', tf.__version__)\""),
}


class DockerSuggestion(BaseModel):
    """Docker image and command suggestion from LLM"""

    image: str = Field(
        ...,
        description="Full Docker image reference (e.g. pytorch/pytorch:2.1.0-cuda12.1-cudnn8-runtime, python:3.11-slim)",
    )
    command: str = Field(
        ...,
        description="Command to run inside the container (e.g. python train.py, bash -c 'pip install torch && python main.py')",
    )


class DockerSuggester:
    """Suggests relevant Docker images and commands based on job configuration."""

    def __init__(self, groq_api_key: Optional[str] = None):
        self.groq_api_key = groq_api_key or config.get("groq.api_key")
        self.llm = None
        self.output_parser = PydanticOutputParser(pydantic_object=DockerSuggestion)

        if self.groq_api_key and self.groq_api_key != "your_groq_api_key_here":
            groq_config = config.get_groq_config()
            self.llm = ChatGroq(
                model=groq_config.get("model", "llama-3.1-8b-instant"),
                temperature=0.2,
                max_tokens=600,
                timeout=30,
                groq_api_key=self.groq_api_key,
            )

    def _envs_from_input(self, user_input: str) -> List[str]:
        """Quick regex fallback to detect env types from user input when not in DB."""
        s = user_input.lower()
        envs: List[str] = []
        if re.search(r"\bnodejs?\b|\bnode\s+setup\b|\bwith\s+node\b", s) and "nodejs" not in envs:
            envs.append("nodejs")
        if re.search(r"\bbun\b", s) and "bun" not in envs:
            envs.append("bun")
        if re.search(r"\bpytorch\b|\btorch\b", s) and "pytorch" not in envs:
            envs.append("pytorch")
        if re.search(r"\btensorflow\b|\btf\b", s) and "tensorflow" not in envs:
            envs.append("tensorflow")
        if re.search(r"\bpython\s+(app|script|env|setup)\b|\bdjango\b|\bflask\b", s) and "python" not in envs:
            envs.append("python")
        if re.search(r"\brust\b", s) and "rust" not in envs:
            envs.append("rust")
        if re.search(r"\bgolang\b|\bgo\s+(lang|version|setup)\b", s) and "go" not in envs:
            envs.append("go")
        if re.search(r"\bjava\b|\bspring\b", s) and "java" not in envs:
            envs.append("java")
        return envs

    def suggest(
        self,
        user_input: str,
        is_gpu: bool = False,
        env_type: Optional[str] = None,
    ) -> DockerSuggestion:
        """
        Suggest a relevant Docker image and command. When env_type is provided (from DB)
        or detected from user_input, uses canonical mapping first for correct images.
        """
        envs = self.suggest_many(user_input, is_gpu, env_type, None)
        return envs[0] if envs else self._fallback(user_input, is_gpu)

    def suggest_many(
        self,
        user_input: str,
        is_gpu: bool = False,
        env_type: Optional[str] = None,
        env_types: Optional[List[str]] = None,
    ) -> List[DockerSuggestion]:
        """
        Suggest workloads for one or more env types. Returns a list of (image, command) - one per env.
        When env_types is provided or parsed from env_type (comma-separated), uses canonical mapping.
        """
        # Parse env types: prefer env_types list, else split env_type by comma, else detect from user_input
        if env_types:
            env_list = [e.strip().lower() for e in env_types if e and e.strip()]
        elif env_type:
            env_list = [e.strip().lower() for e in env_type.split(",") if e.strip()]
        else:
            env_list = self._envs_from_input(user_input)

        if not env_list:
            return [self._suggest_single_llm(user_input, is_gpu, "")]

        result: List[DockerSuggestion] = []
        for env in env_list:
            m = ENV_TYPE_TO_DOCKER_CPU if not is_gpu and env in ENV_TYPE_TO_DOCKER_CPU else ENV_TYPE_TO_DOCKER
            if env in m:
                img, cmd = m[env]
                result.append(DockerSuggestion(image=img, command=cmd))
            elif self.llm:
                try:
                    single = self._suggest_single_llm(user_input, is_gpu, env)
                    result.append(single)
                except Exception:
                    result.append(self._fallback(user_input, is_gpu))
            else:
                result.append(self._fallback(user_input, is_gpu))

        return result if result else [self._suggest_single_llm(user_input, is_gpu, "")]

    def _suggest_single_llm(self, user_input: str, is_gpu: bool, env_hint: str) -> DockerSuggestion:
        """Get a single suggestion via LLM (used when no canonical mapping or env_list empty)."""
        if not self.llm:
            return self._fallback(user_input, is_gpu)

        system_prompt = """You are an expert at selecting Docker images and commands for cloud compute workloads.

Given a user's natural language description of what they want to run, suggest:
1. **image**: A real, published Docker Hub image (or other registry) that best matches the workload.
   - Use official images when possible: python:X.Y, node:X, pytorch/pytorch, tensorflow/tensorflow, etc.
   - For GPU workloads, use CUDA-enabled images: pytorch/pytorch:2.1.0-cuda12.1-cudnn8-runtime, nvidia/cuda:12.1-runtime, etc.
   - For CPU workloads, prefer slim/runtime variants: python:3.11-slim, node:20-alpine.
   - Always include a specific tag (avoid :latest when a version is known).
2. **command**: The shell command to run inside the container.
   - For Python: typically "python train.py", "python main.py", "python -c '...'"
   - For quick demos: "python -c 'import torch; print(torch.__version__)'"
   - For ML training: "python train.py" or the actual script name if implied
   - Keep it simple; the user can override if needed.

Rules:
- Return ONLY valid, widely-used images. No made-up image names.
- NEVER use ubuntu, debian, or base OS images as the workload image. Use runtime images: node, python, pytorch, etc.
- For "nodejs setup", "with node", "node environment" -> node:20 or node:20-alpine
- For "pytorch", "torch" -> pytorch/pytorch with CUDA tag (GPU) or -cpu (CPU)
- For "tensorflow" -> tensorflow/tensorflow
- For "python script" -> python:3.11-slim
- For generic "run something" -> python:3.11-slim with a placeholder command
- The command should be a single string that runs when passed to `docker run <image> <command>`
"""
        human = f"""User wants to run: "{user_input}"

Instance type: {"GPU" if is_gpu else "CPU"}
{"Use a CUDA-enabled image (e.g. pytorch/pytorch with cuda tag, nvidia/cuda) for GPU workloads." if is_gpu else "Use a standard image suitable for CPU."}

{self.output_parser.get_format_instructions()}"""

        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=human),
            ]
            response = self.llm.invoke(messages)
            return self.output_parser.parse(response.content)
        except Exception as e:
            print(f"[docker_suggester] LLM parse failed: {e}")
            return self._fallback(user_input, is_gpu)

    def _fallback(self, user_input: str, is_gpu: bool) -> DockerSuggestion:
        """Fallback when LLM is unavailable or fails."""
        if is_gpu:
            return DockerSuggestion(
                image="pytorch/pytorch:2.1.0-cuda12.1-cudnn8-runtime",
                command="python -c \"import torch; print('PyTorch:', torch.__version__, 'CUDA:', torch.cuda.is_available())\"",
            )
        return DockerSuggestion(
            image="python:3.11-slim",
            command="python -c \"print('Hello from container')\"",
        )
