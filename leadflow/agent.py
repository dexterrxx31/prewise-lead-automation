import hashlib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


PACK = Path(__file__).resolve().parents[1] / "prompts"
SCHEMA = json.loads((PACK / "schema.json").read_text())
FIELDS = SCHEMA["required"]


class InvalidOutput(ValueError):
    pass


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InvalidOutput("schema_keys")
    return result


def parse_output(raw):
    clean = raw.strip()
    try:
        value = json.loads(clean, object_pairs_hook=unique_object)
    except json.JSONDecodeError:
        # A valid object may be wrapped in Markdown fences by a chat model.
        fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", clean, re.S | re.I)
        if not fenced:
            raise InvalidOutput("malformed_json") from None
        try:
            value = json.loads(fenced.group(1), object_pairs_hook=unique_object)
        except json.JSONDecodeError:
            raise InvalidOutput("malformed_json") from None
    if not isinstance(value, dict) or set(value) != set(FIELDS):
        raise InvalidOutput("schema_keys")
    for name, value_for_field in value.items():
        limit = SCHEMA["properties"][name]["maxLength"]
        if value_for_field is not None and (
            not isinstance(value_for_field, str) or not value_for_field.strip() or len(value_for_field) > limit
        ):
            raise InvalidOutput("schema_value")
    return value


def grounding(value, message):
    normalized = " ".join(message.casefold().split())
    return {
        key: quote if quote and " ".join(quote.casefold().split()) in normalized else None
        for key, quote in value.items()
    }


@dataclass
class Extraction:
    fields: dict
    model: str
    prompt: str
    attempts: list
    ok: bool
    source: str = "model"
    output: dict | None = None

    def audit(self):
        # Exact quotes may contain personal data. Record their verification result and digests.
        return {
            "model": self.model, "prompt": self.prompt, "attempts": self.attempts,
            "grounded_fields": sorted(key for key, value in self.fields.items() if value),
            "mode": self.source,
        }


class Agent:
    def __init__(self, prompt="v2", complete=None, model=None, timeout=None):
        if prompt not in ("v1", "v2"):
            raise ValueError("unknown prompt version")
        self.prompt = prompt
        self.system = (PACK / prompt / "extract.txt").read_text()
        self.repair = (PACK / "repair.txt").read_text()
        self.model_path = os.environ.get("LEADFLOW_GGUF")
        self.base_url = os.environ.get("LEADFLOW_MODEL_URL")
        self.model = model or os.environ.get("LEADFLOW_MODEL", "phi3-mini")
        self.timeout = timeout or float(os.environ.get("LEADFLOW_MODEL_TIMEOUT", "25"))
        self.complete = complete or self.complete_with_provider

    def skipped(self, reason):
        return Extraction({}, self.model, self.prompt, [], False, reason)

    def complete_with_provider(self, instructions, user):
        if self.model_path:
            gpu_layers = os.environ.get("LEADFLOW_GPU_LAYERS", "0")
            command = [
                os.environ.get("LEADFLOW_LLAMA_BIN", "llama-completion"),
                "-m", self.model_path, "--single-turn", "--no-display-prompt",
                "--simple-io", "--no-warmup",
                "-ngl", gpu_layers,
                "-t", os.environ.get("LEADFLOW_THREADS", "4"),
                "-c", "3072", "-n", "220", "--temp", "0", "--seed", "42",
                "-sys", instructions, "-p", user, "--json-schema-file", str(PACK / "schema.json"),
            ]
            if gpu_layers == "0":
                command.extend(["--device", "none", "--no-op-offload", "--fit", "off"])
            result = subprocess.run(command, capture_output=True, text=True, timeout=self.timeout, check=True)
            return result.stdout.strip().removesuffix("[end of text]").strip(), None
        if not self.base_url:
            raise FileNotFoundError("model_not_configured")
        payload = {
            "model": self.model, "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": user},
            ],
            "temperature": 0, "max_tokens": 220,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "qualification", "strict": True, "schema": SCHEMA},
            },
        }
        headers = {"Content-Type": "application/json"}
        if key := os.environ.get("LEADFLOW_MODEL_KEY"):
            headers["Authorization"] = f"Bearer {key}"
        request = urllib.request.Request(
            self.base_url.rstrip("/") + "/chat/completions",
            json.dumps(payload).encode(), headers,
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.load(response)
        return data["choices"][0]["message"]["content"], data.get("usage")

    def extract(self, message):
        attempts = []
        for index in range(3):
            start = time.perf_counter()
            record = {"attempt": index + 1, "repair": index > 0}
            try:
                raw, usage = self.complete(
                    self.system if index == 0 else f"{self.system}\n{self.repair}",
                    json.dumps({"inbound_message": message}, ensure_ascii=False),
                )
                record["output_sha256"] = hashlib.sha256(raw.encode()).hexdigest()
                if usage:
                    record["usage"] = {key: usage[key] for key in ("prompt_tokens", "completion_tokens") if key in usage}
                value = parse_output(raw)
                grounded = grounding(value, message)
                record["discarded_unquoted_fields"] = sorted(
                    key for key in FIELDS if value[key] and not grounded[key]
                )
                record["status"] = "validated"
                return Extraction(grounded, self.model, self.prompt, attempts, True, output=value)
            except InvalidOutput as error:
                record["status"] = str(error)
            except (TimeoutError, subprocess.TimeoutExpired):
                record["status"] = "timeout"
            except FileNotFoundError:
                record["status"] = "model_unavailable"
            except urllib.error.HTTPError as error:
                record["status"] = f"provider_http_{error.code}"
            except (OSError, subprocess.CalledProcessError, KeyError, TypeError, AttributeError, json.JSONDecodeError):
                record["status"] = "provider_error"
            finally:
                record["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 2)
                attempts.append(record)
            if record["status"] == "model_unavailable":
                break
            if index < 2:
                time.sleep(0.05 * 2 ** index)
        return Extraction({}, self.model, self.prompt, attempts, False, "fallback")
