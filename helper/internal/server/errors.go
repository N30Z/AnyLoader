package server

import (
	"encoding/json"
	"net/http"
)

// ErrorCode is one of the error codes from HELPER_CONCEPT.md §5.
type ErrorCode string

const (
	CodeUnauthorized    ErrorCode = "unauthorized"
	CodeForbiddenOrigin ErrorCode = "forbidden_origin"
	CodeInvalidRequest  ErrorCode = "invalid_request"
	CodeNotFound        ErrorCode = "not_found"
	CodeConflict        ErrorCode = "conflict"
	CodeInternalError   ErrorCode = "internal_error"
	CodePairingRejected ErrorCode = "pairing_rejected"
	CodePairingTimeout  ErrorCode = "pairing_timeout"
)

type errorBody struct {
	Code    ErrorCode `json:"code"`
	Message string    `json:"message"`
}

type errorEnvelope struct {
	Error errorBody `json:"error"`
}

// writeError writes the standard error envelope from HELPER_CONCEPT.md §5:
// { "error": { "code": ..., "message": ... } }
func writeError(w http.ResponseWriter, status int, code ErrorCode, message string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(errorEnvelope{Error: errorBody{Code: code, Message: message}})
}

// writeJSON writes v as a JSON response body with the given status code.
func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
