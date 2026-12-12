import { ApiError } from "./api";

/** User-facing message for any thrown value. */
export function errorMessage(e: unknown, fallback = "Something went wrong. Please try again."): string {
  if (e instanceof ApiError) {
    const fields = Object.values(e.fieldErrors);
    return fields[0] ?? e.message ?? fallback;
  }
  return fallback;
}
