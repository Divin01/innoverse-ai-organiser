import { shift, type Data } from "./organiser";

export function exampleData(today: string): Data {
  const yesterday = shift(today, -1);
  return {
    name: "Divin Daniel",
    dark: false,
    projects: [
      { id: "design", name: "Design", colour: "violet" },
      { id: "dev", name: "Development", colour: "blue" },
      { id: "personal", name: "Personal", colour: "amber" },
    ],
    tasks: [
      { id: "a", title: "Review the onboarding wireframes", projectId: "design", date: yesterday, owner: "Divin", noteId: "sync", pinned: true, completed: "" },
      { id: "b", title: "Finalise the API documentation", projectId: "dev", date: today, owner: "Divin", noteId: "sprint", pinned: true, completed: "" },
      { id: "c", title: "Book a dentist appointment", projectId: "personal", date: today, owner: "", noteId: "week", pinned: false, completed: "" },
      { id: "d", title: "Share design assets with the team", projectId: "design", date: today, owner: "Divin", noteId: "sync", pinned: false, completed: today },
      { id: "e", title: "Test the new authentication flow", projectId: "dev", date: shift(today, 1), owner: "Divin", noteId: "sprint", pinned: false, completed: "" },
      { id: "f", title: "Plan a weekend hike", projectId: "personal", date: "", owner: "", noteId: "week", pinned: false, completed: "" },
      { id: "g", title: "Schedule the usability sessions", projectId: "design", date: shift(today, 2), owner: "Nia", noteId: "sync", pinned: false, completed: "" },
    ],
    notes: [
      { id: "sync", title: "Design team sync", projectId: "design", colour: "violet", date: yesterday,
        summary: "We reviewed the onboarding flow and agreed on a simpler first step for new users.",
        text: "Design sync - reduce sign-up friction. We agreed on a simpler first step. Divin to review the onboarding wireframes today and share design assets with the team tomorrow. Nia will schedule the usability sessions in three days." },
      { id: "sprint", title: "Sprint planning", projectId: "dev", colour: "blue", date: yesterday,
        summary: "This sprint focuses on API documentation, authentication and the next release.",
        text: "Priority for the next release is authentication. Divin will finalise the API documentation tomorrow and test the new authentication flow the day after." },
      { id: "week", title: "Weekly reset", projectId: "personal", colour: "amber", date: shift(today, -3),
        summary: "A few personal errands to take care of and ideas for getting outdoors this weekend.",
        text: "Personal errands - book a dentist appointment in three days. Make time to get outdoors, maybe with friends. Plan a weekend hike." },
    ],
  };
}
