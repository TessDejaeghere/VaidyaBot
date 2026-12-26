import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

// Eigen OpenRouter-sleutel invullen. Een apart veld en geen gewoon bericht, zodat de sleutel nooit in een gesprek bewaard wordt.
export default function SleutelPaneel() {
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);

  const save = async () => {
    if (!key.trim() || busy) return;
    setBusy(true);
    try {
      await callAction({ name: "save_key", payload: { key: key.trim() } });
      setKey("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="p-3 rounded-md" style={{ border: "1px solid #C9A227", maxWidth: 560 }}>
      <h3 className="font-bold mb-1" style={{ color: "#6D2B22" }}>Your OpenRouter key</h3>
      <p className="text-sm mb-2">{props.status}</p>
      <ol className="text-sm mb-3" style={{ listStyle: "decimal", paddingLeft: 20 }}>
        <li>Sign in or make an account on <a href="https://openrouter.ai" target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>openrouter.ai</a>.</li>
        <li>Add some credit: <a href="https://openrouter.ai/settings/credits" target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>Credits</a>.</li>
        <li>Make a key: <a href="https://openrouter.ai/settings/keys" target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>Keys</a>. Copy it and paste it here.</li>
      </ol>
      <div className="flex gap-2">
        <Input type="password" autoComplete="off" aria-label="OpenRouter key" placeholder="sk-or-…" value={key}
          onChange={(e) => setKey(e.target.value)} onKeyDown={(e) => e.key === "Enter" && save()} />
        <Button onClick={save} disabled={busy || !key.trim()}>{busy ? "Checking…" : "Save"}</Button>
      </div>
      <p className="text-xs mt-2">The key stays on this computer, in your folder “VaidyaBot data”. Never share it with anyone.</p>
    </div>
  );
}
