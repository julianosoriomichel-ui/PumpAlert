import os, json, asyncio, websockets
from dotenv import load_dotenv

load_dotenv()
WS = os.getenv("EVM_WS","").strip()
WATCH = [a.strip().lower() for a in os.getenv("WATCH_WALLETS","").split(",") if a.strip()]

if not WS:
    print("Set EVM_WS in your .env (e.g., a free Alchemy or Infura WebSocket URL).")
    raise SystemExit(1)
if not WATCH:
    print("Set WATCH_WALLETS in your .env (comma-separated addresses).")
    raise SystemExit(1)

SUB_MSG = {
  "jsonrpc":"2.0","id":1,"method":"alchemy_pendingTransactions",
  "params":[{"fromAddress":WATCH, "toAddress":WATCH, "hashesOnly":False}]
}

async def main():
    async with websockets.connect(WS) as ws:
        await ws.send(json.dumps(SUB_MSG))
        print("Watching pending txs for", len(WATCH), "wallet(s)…")
        while True:
            raw = await ws.recv()
            msg = json.loads(raw)
            if "params" in msg and "result" in msg["params"]:
                tx = msg["params"]["result"]
                print("TX:", tx.get("hash"), "from", tx.get("from"), "to", tx.get("to"))

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped.")
