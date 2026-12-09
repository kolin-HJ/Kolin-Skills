export class InvariantError extends Error {
  readonly code: string;
  readonly context: Record<string, unknown>;

  constructor(code: string, message: string, context: Record<string, unknown> = {}) {
    super(`[${code}] ${message}`);
    this.name = "InvariantError";
    this.code = code;
    this.context = context;
  }
}

export function invariant(
  condition: unknown,
  code: string,
  message: string,
  context: Record<string, unknown> = {},
): asserts condition {
  if (!condition) {
    throw new InvariantError(code, message, context);
  }
}

export function assertNever(value: never, code = "UNREACHABLE_STATE"): never {
  throw new InvariantError(code, `Unhandled union variant: ${JSON.stringify(value)}`, { value });
}
