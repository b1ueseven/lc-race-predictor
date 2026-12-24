import { redirect } from "next/navigation";

/** Its own page until both imports moved to /import. Kept for bookmarks. */
export default function Page() {
  redirect("/import?from=athletic");
}
