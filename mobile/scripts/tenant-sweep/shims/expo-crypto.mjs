// Node shim of expo-crypto for scripts/tenant-sweep.ts (see ../loader.mjs).
import { randomUUID as nodeRandomUUID } from "node:crypto";

export const randomUUID = () => nodeRandomUUID();
