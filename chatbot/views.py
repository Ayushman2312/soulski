import json

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .engine import Barfi
from .models import ChatLog

CTX = "barfi_ctx"


@require_POST
def chat(request):
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        payload = {}
    message = str(payload.get("message", ""))[:500]

    bot = Barfi(ctx=request.session.get(CTX, {}))
    reply = bot.respond(message)
    if reply.get("ctx"):
        ctx = dict(request.session.get(CTX, {}))
        ctx.update(reply["ctx"])
        request.session[CTX] = ctx

    if message.strip():
        if not request.session.session_key:
            request.session.save()
        ChatLog.objects.create(session_key=request.session.session_key or "", message=message,
                               intent=reply.get("intent", ""), matched=(reply.get("matched") or "")[:200])
    return JsonResponse({"blocks": reply["blocks"], "suggestions": reply["suggestions"], "intent": reply.get("intent")})
