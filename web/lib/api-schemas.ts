// Zod schemas mirroring the FastAPI response shapes.
// If the backend response drifts from these, our parsing throws immediately
// instead of silently rendering garbage in the UI.

import { z } from "zod";

// --- Auth ---

export const LoginResponse = z.object({
  access_token: z.string(),
  refresh_token: z.string(),
  token_type: z.literal("bearer"),
});
export type LoginResponse = z.infer<typeof LoginResponse>;

export const AccessTokenOnly = z.object({
  access_token: z.string(),
  token_type: z.literal("bearer"),
});
export type AccessTokenOnly = z.infer<typeof AccessTokenOnly>;

// --- Users ---

export const UserOut = z.object({
  id: z.string(),
  farm_id: z.string().nullable(),
  email: z.string().nullable(),
  phone: z.string().nullable(),
  full_name: z.string(),
  role: z.enum(["owner", "manager", "worker"]),
  language: z.string(),
  whatsapp_opt_in: z.boolean(),
  is_active: z.boolean(),
  created_at: z.string(),
});
export type UserOut = z.infer<typeof UserOut>;

// --- Farms ---

export const FarmOut = z.object({
  id: z.string(),
  name: z.string(),
  country: z.string(),
  region: z.string().nullable(),
  timezone: z.string(),
  owner_id: z.string(),
  created_at: z.string(),
});
export type FarmOut = z.infer<typeof FarmOut>;

// --- Backend error format ---

export const BackendError = z.object({
  code: z.string(),
  message: z.string(),
  details: z.record(z.string(), z.unknown()).optional(),
});
export type BackendError = z.infer<typeof BackendError>;
