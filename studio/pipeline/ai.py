"""One structured request to the AI chosen in Settings: Claude (Anthropic) or Gemini (Google).

Both get the same prompt and the same Pydantic model, and both answer with JSON that fits it. Returns the parsed
model, or None when the model declined or its answer didn't fit (the caller turns that into a plain message).
"""
from .. import config


def media_type(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "image/png"


def parse(prompt, model_cls, image=None):
    """prompt: text. image: the bytes of a screenshot to send before the prompt, or None."""
    config.require_keys(voice=False)
    if config.ai_provider() == "gemini":
        return _gemini(prompt, model_cls, image)
    return _claude(prompt, model_cls, image)


def _claude(prompt, model_cls, image):
    import base64

    import anthropic
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    if image is not None:
        content = [{"type": "image", "source": {"type": "base64", "media_type": media_type(image),
                                                "data": base64.standard_b64encode(image).decode()}},
                   {"type": "text", "text": prompt}]
    else:
        content = prompt
    resp = client.messages.parse(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        output_config={"effort": "high"},
        messages=[{"role": "user", "content": content}],
        output_format=model_cls,
    )
    if resp.stop_reason == "refusal":
        return None
    return resp.parsed_output


def _gemini(prompt, model_cls, image):
    from google import genai
    from google.genai import types
    from pydantic import ValidationError
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    contents = ([types.Part.from_bytes(data=image, mime_type=media_type(image))] if image is not None else []) + [prompt]
    from google.genai import errors
    try:
        resp = _gemini_request(client, types, contents, model_cls)
    except errors.ClientError as e:
        if getattr(e, "code", None) == 404:
            raise config.SetupProblem(f"Gemini doesn't offer the model {config.GEMINI_MODEL} to this API key. Set "
                               "GEMINI_MODEL to a current model (see ai.google.dev, Models). "
                               + config.where_keys_go("GEMINI_MODEL").replace("add GEMINI_MODEL", "change GEMINI_MODEL")
                               + " Google said: " + str(e)[:300]) from None
        raise
    text = getattr(resp, "text", None)
    if not text:   # blocked, or no answer
        return None
    try:
        return model_cls.model_validate_json(text)
    except ValidationError:
        return None


def _gemini_request(client, types, contents, model_cls):
    return client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=model_cls.model_json_schema(),
            max_output_tokens=16000,
        ),
    )
