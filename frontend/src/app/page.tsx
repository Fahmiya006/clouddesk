import { redirect } from "next/navigation";

// The home page sends people to the dashboard.
// Once login exists, this will check the session first.
export default function Home() {
  redirect("/dashboard");
}
