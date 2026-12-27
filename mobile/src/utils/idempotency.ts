const IDEMPOTENCY_MIN_LENGTH = 8;
const IDEMPOTENCY_MAX_LENGTH = 128;

function randomHexSegment(length: number): string {
  let out = "";
  while (out.length < length) {
    out += Math.floor(Math.random() * 0x100000000)
      .toString(16)
      .padStart(8, "0");
  }
  return out.slice(0, length);
}

/** Generates a backend-compatible Idempotency-Key (8-128 chars) safe on Hermes/RN and Node. */
export function generateIdempotencyKey(): string {
  const webCrypto = globalThis.crypto;
  if (webCrypto && typeof webCrypto.randomUUID === "function") {
    return webCrypto.randomUUID();
  }
  if (webCrypto && typeof webCrypto.getRandomValues === "function") {
    const bytes = new Uint8Array(16);
    webCrypto.getRandomValues(bytes);
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `fe-${hex}`;
  }
  const timestamp = Date.now().toString(36);
  return `fe-${timestamp}-${randomHexSegment(24)}`;
}

/** Trims and validates a caller-supplied Idempotency-Key against backend constraints. */
export function validateIdempotencyKey(raw: string): string {
  if (typeof raw !== "string") {
    throw new Error("Idempotency-Key must be a string.");
  }
  const trimmed = raw.trim();
  if (!trimmed) {
    throw new Error("Idempotency-Key cannot be empty.");
  }
  if (
    trimmed.length < IDEMPOTENCY_MIN_LENGTH ||
    trimmed.length > IDEMPOTENCY_MAX_LENGTH
  ) {
    throw new Error(
      `Idempotency-Key must be between ${IDEMPOTENCY_MIN_LENGTH} and ${IDEMPOTENCY_MAX_LENGTH} characters.`,
    );
  }
  if (/[\x00-\x1f\x7f\s]/.test(trimmed)) {
    throw new Error("Idempotency-Key must not contain whitespace or control characters.");
  }
  return trimmed;
}
