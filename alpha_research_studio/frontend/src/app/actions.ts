"use server";

import { signOut } from "@/auth";

/** Sign out and return to the overview (used by the user menu and the account page). */
export async function signOutAction() {
  await signOut({ redirectTo: "/" });
}
