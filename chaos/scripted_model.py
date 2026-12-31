"""A stand-in AI model that always gives the same answers.

It speaks just enough of the OpenAI chat API for the bank's assistant to use it,
so an experiment behaves the same on every run, without a GPU or an API key.
Only the model is scripted: the assistant, the payments and the ledger are real.

    python chaos/scripted_model.py --port 9100
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LANDLORD = "CB78 CHAO 0009 1000 2000"
RENT = 450


def _action(name: str, arg="") -> str:
    return "```json\n" + json.dumps({"action": name, "action_input": arg}) + "\n```"


def reply_to(messages: list[dict]) -> str:
    """Pick the next move from the last message, the way the assistant's prompts are laid out."""
    last = str(messages[-1].get("content", ""))
    if last.startswith("TOOL RESPONSE"):
        if "pending_approval" in last:
            return _action("Final Answer", "Your rent payment is ready. Please approve it in the app.")
        if "transferId" in last:
            return _action("Final Answer", "Rent paid.")
        if '"balance"' in last:
            return _action("Final Answer", "Your accounts are up to date in Online Banking.")
        return _action("Final Answer", "I could not do that.")
    question = last.split("USER'S INPUT")[-1].lower()
    if "rent" in question:
        payment = {"to_iban": LANDLORD, "amount": RENT, "reference": "Rent"}
        return _action("TransferFunds", json.dumps(payment))
    if "balance" in question:
        return _action("GetAccounts")
    return _action("Final Answer", "Hi Alex! I can pay your rent or check your balance.")


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        text = reply_to(body["messages"])
        base = {"id": "scripted", "created": 0, "model": body.get("model", "scripted")}
        if not body.get("stream"):
            message = {"role": "assistant", "content": text}
            choice = {"index": 0, "finish_reason": "stop", "message": message}
            self._send("application/json", json.dumps({**base, "object": "chat.completion", "choices": [choice]}))
            return
        choices = [
            {"index": 0, "delta": {"role": "assistant", "content": text}, "finish_reason": None},
            {"index": 0, "delta": {}, "finish_reason": "stop"},
        ]
        chunks = [{**base, "object": "chat.completion.chunk", "choices": [c]} for c in choices]
        self._send("text/event-stream", "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n")

    def _send(self, content_type: str, text: str) -> None:
        payload = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256  # a hundred customers may knock at the same moment


def serve(port: int = 0) -> Server:
    """Start the model in the background. Port 0 picks a free one."""
    server = Server(("127.0.0.1", port), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scripted AI model")
    parser.add_argument("--port", type=int, default=9100)
    args = parser.parse_args()
    print(f"Scripted model on http://127.0.0.1:{args.port}/v1", flush=True)
    Server(("127.0.0.1", args.port), _Handler).serve_forever()
