// Store only fixed enums, status, and provider UUID. Never persist response
// text, headers, payloads, recipient addresses, secrets, or exception messages.
const CODES = new Set(["API_EXCEPTION", "INVALID_IN_PAYLOAD", "NON_VALIDATING_IN_PAYLOAD",
  "ENDPOINT_PERMISSION_DENIED", "INVALID_API_KEY", "API_KEY_INVALID", "API_KEY_DISABLED",
  "RATE_LIMIT_EXCEEDED", "UNAUTHORIZED", "FORBIDDEN"]);
const FIELDS = new Set(["sender", "to", "subject", "text_body", "custom_headers", "api_key", "html_body"]);
const PHASES = new Set(["response", "invalid_json", "transport", "timeout"]);
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
export function deliveryDiagnostic(response, result, phase) {
  const code = result?.data?.error_code ?? result?.error_code;
  const normalized = typeof code === "string" ? code.replace(/^E_ApiResponseCodes\./, "") : "";
  const field = result?.data?.field_validation_errors?.fieldname ?? result?.field_validation_errors?.fieldname;
  const requestId = result?.request_id;
  return {
    phase: PHASES.has(phase) ? phase : "transport",
    httpStatus: Number.isInteger(response?.status) && response.status >= 100 && response.status <= 599 ? response.status : null,
    errorCode: CODES.has(normalized) ? normalized : code == null ? null : "OTHER",
    requestId: typeof requestId === "string" && UUID.test(requestId) ? requestId.toLowerCase() : null,
    field: FIELDS.has(field) ? field : null,
  };
}
