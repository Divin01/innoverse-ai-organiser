import Image from "next/image";
import { CalendarDays, CheckSquare2, ChevronsUpDown, CircleHelp, FileText, Folder, House, PanelLeftClose, PanelLeftOpen, Plus, Search, Settings2, Settings, X, type LucideIcon } from "lucide-react";
import type { Profile } from "./context";
import mark from "@/app/icon.svg";
import { useWorkspace } from "./context";
import { IconButton } from "./ui";
import type { Screen } from "@/lib/organiser";

const pages: [Screen, LucideIcon][] = [["Home", House], ["My tasks", CheckSquare2], ["Notes", FileText], ["Calendar", CalendarDays]];

function Links({ mobile = false }: { mobile?: boolean }) {
  const { data, navigate, screen } = useWorkspace();
  const count = data.tasks.filter(t => !t.completed).length;
  return pages.map(([name, Icon]) => <button key={name} onClick={() => navigate(name)}
    title={name} aria-label={mobile && name === "My tasks" ? "Tasks" : name} aria-current={screen === name ? "page" : undefined} className="nav-link">
    <Icon size={20} /><span>{mobile && name === "My tasks" ? "Tasks" : name}</span>
    {!mobile && name === "My tasks" && count > 0 && <small>{count}</small>}
  </button>);
}

export function Avatar({ profile }: { profile: Profile }) {
  const words = profile.name.trim().split(/\s+/);
  const initials = words.length > 1 ? [words[0], words[words.length - 1]] : words;
  return !profile.id && profile.name === "Divin Daniel"
    ? <Image alt="" src="/divin-avatar.webp" width={38} height={38} unoptimized/>
    : <b aria-hidden>{initials.map(word => Array.from(word)[0]).join("").toUpperCase()}</b>;
}

export function Sidebar({ drawer = false }: { drawer?: boolean }) {
  const { data, profiles, navigate, project, open, editProject, compact, setCompact } = useWorkspace();
  return <aside className={"sidebar" + (drawer ? " drawer" : "")}>
    <div className="brand-row">
      <button onClick={() => navigate("Home")} aria-label="Mira home" className="brand">
        <Image src={mark} width={37} height={37} alt="" unoptimized /> <span>Mira</span>
      </button>
      {drawer ? <IconButton icon={X} label="Close navigation" onClick={() => open(null)} /> :
        <IconButton icon={compact ? PanelLeftOpen : PanelLeftClose} label={compact ? "Expand sidebar" : "Collapse sidebar"} onClick={() => setCompact(!compact)} />}
    </div>
    <button className="search-btn" onClick={() => open({ kind: "search" })} aria-label="Search" title="Search">
      <Search size={18}/><span>Search</span><kbd>Ctrl K</kbd>
    </button>
    <nav aria-label="Workspace" className="nav-body">
      <h2 className="nav-label">Workspace</h2>
      <Links />
      <div className="projects-label"><h2 className="nav-label">Projects</h2>
        <IconButton icon={Plus} label="New project" size={17} onClick={() => editProject()}/>
      </div>
      {!data.projects.length && <button type="button" className="nav-link create-folder" title="Create project" onClick={() => editProject()}>
        <Folder size={18}/><span>Create project</span>
      </button>}
      {data.projects.map(p => <button className="nav-link project-link" title={p.name} aria-label={p.name} data-colour={p.colour}
          key={p.id} aria-current={p.id === project?.id ? "page" : undefined} onClick={() => navigate("Project", p.id)}>
        <Folder size={19} /><span>{p.name}</span>
      </button>)}
    </nav>
    <div className="nav-bottom">
      <button className="nav-link" title="Settings" aria-label="Settings" onClick={() => open({ kind: "settings" })}><Settings size={20}/><span>Settings</span></button>
      <button className="nav-link" title="Help & shortcuts" aria-label="Help and shortcuts" onClick={() => open({ kind: "help" })}><CircleHelp size={20}/><span>Help &amp; shortcuts</span></button>
      <button className="profile" title="Workspace settings" onClick={() => open({ kind: "settings" })}>
        <Avatar profile={profiles.current}/>
        <span><strong>{profiles.current.name}</strong>Switch profile</span><ChevronsUpDown size={16}/>
      </button>
    </div>
  </aside>;
}

export function MobileNav() {
  const { open } = useWorkspace();
  return <nav aria-label="Main navigation" className="mobile-nav"><Links mobile/>
    <button className="nav-link" onClick={() => open({ kind: "navigation" })}><Settings2 size={20}/><span>More</span></button>
  </nav>;
}
