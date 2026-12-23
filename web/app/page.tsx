import { cookies } from "next/headers";
import FrontPage from "@/components/FrontPage";
import HomePage from "@/components/HomePage";

/** The team's home page for a logged-in coach (or someone in the demo team), the public front page for everyone else. */
export default async function Page() {
  const jar = await cookies();
  // Only decides which page to show: the API checks the login itself before giving out any team data.
  return jar.has("coach_session") || jar.has("coach_demo") ? <HomePage /> : <FrontPage />;
}
