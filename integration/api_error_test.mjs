import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const apiSource = await readFile(new URL("../backend/static/api.js", import.meta.url), "utf8");
const apiUrl = `data:text/javascript;base64,${Buffer.from(apiSource).toString("base64")}`;
const { scenarioApi } = await import(apiUrl);

async function rejectsWith(body, expected) {
  globalThis.fetch = async () => new Response(JSON.stringify(body), {
    status: 422,
    headers: { "Content-Type": "application/json" },
  });
  await assert.rejects(scenarioApi.deploy("scenario-test"), (error) => {
    assert.equal(error.message, expected);
    return true;
  });
}

await rejectsWith({ detail: {
  message: "El escenario guardado no supera la validación previa al despliegue.",
  errors: [
    { path: "devices[0].config.rack", message: "Invalid rack value" },
    { path: "devices[0].config.slot", message: "Invalid slot value" },
  ],
} }, "devices[0].config.rack: Invalid rack value · devices[0].config.slot: Invalid slot value");

await rejectsWith({ detail: [
  { loc: ["body", "devices", 1, "config", "slot"], msg: "Input should be greater than or equal to 0" },
] }, "devices[1].config.slot: Input should be greater than or equal to 0");

await rejectsWith({ detail: { message: "El escenario no supera el preflight." } }, "El escenario no supera el preflight.");
console.log("API validation error formatting passed for deployment, FastAPI, and message-only responses.");
