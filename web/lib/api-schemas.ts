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

const NewPassword = z
  .string("Choose a password.")
  .min(10, "Your password needs at least 10 characters.")
  .max(128, "Your password can have at most 128 characters.");

// Same limits as OwnerRegister on the backend, with messages people can act on.
export const SignUpRequest = z.object({
  full_name: z
    .string("Enter your name.")
    .trim()
    .min(1, "Enter your name.")
    .max(200, "That name is too long."),
  email: z
    .string("Enter your email address.")
    .trim()
    .pipe(z.email("Enter a valid email address.")),
  password: NewPassword,
});

export const ForgotPasswordRequest = SignUpRequest.pick({ email: true });

export const ResetPasswordRequest = z.object({
  token: z.string().min(1),
  password: NewPassword,
});

export const VerifyEmailRequest = z.object({ token: z.string().min(1) });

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
  // Missing until the API that sends it is deployed.
  email_check_pending: z.boolean().default(false),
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

// --- Plots ---

export const PlotOut = z.object({
  id: z.string(),
  farm_id: z.string(),
  // The plot this one is a section of. Missing until the API that sends it is deployed.
  part_of_id: z.string().nullable().default(null),
  name: z.string(),
  crop: z.string().nullable(),
  planted_at: z.string().nullable(),
  active: z.boolean(),
  area_ha: z.number(),
  boundary: z.object({
    type: z.literal("Polygon"),
    coordinates: z.array(z.array(z.array(z.number()))),
  }),
  boundary_is_approximate: z.boolean(),
});
export type PlotOut = z.infer<typeof PlotOut>;

// What the plot form sends, both for a new plot and for changes.
export const PlotInput = z.object({
  name: z
    .string("Give the plot a name.")
    .trim()
    .min(1, "Give the plot a name.")
    .max(120, "That plot name is too long."),
  crop: z.string().trim().max(80, "That crop name is too long.").nullable(),
  boundary: PlotOut.shape.boundary,
  boundary_is_approximate: z.boolean(),
});
export type PlotInput = z.infer<typeof PlotInput>;

// The sections a plot is divided into. The backend checks that they fill it.
export const SplitInput = z.object({
  sections: z
    .array(PlotInput.pick({ name: true, boundary: true }))
    .min(2, "Divide the plot into two sections."),
});

// --- Satellite readings ---

export const ObservationOut = z.object({
  id: z.string(),
  source: z.enum(["S1", "S2", "L8", "L9"]),
  acquired_at: z.string(),
  ndvi_mean: z.number().nullable(),
  // Missing until the API that sends it is deployed.
  on_earlier_outline: z.boolean().default(false),
});
export type ObservationOut = z.infer<typeof ObservationOut>;

// A sudden radar drop between two days. May be a harvest, but is not confirmed.
export const PossibleCutOut = z.object({
  after: z.string(),
  before: z.string(),
  fall_db: z.number(),
});
export type PossibleCutOut = z.infer<typeof PossibleCutOut>;

// --- Backend error format ---

export const BackendError = z.object({
  code: z.string(),
  message: z.string(),
  details: z.record(z.string(), z.unknown()).optional(),
});
export type BackendError = z.infer<typeof BackendError>;
