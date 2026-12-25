import * as Menu from "@radix-ui/react-dropdown-menu";
import { Check, ChevronDown, Plus, type LucideIcon } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { useWorkspace } from "./context";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { label: string; icon: LucideIcon; size?: number };
export function IconButton({ label, icon: Icon, size = 18, className = "", ...props }: ButtonProps) {
  return <button type="button" aria-label={label} title={label} className={"icon-btn " + className} {...props}>
    <Icon size={size} aria-hidden />
  </button>;
}

export type Option = { label: string; icon?: LucideIcon; action: () => void; danger?: boolean; selected?: boolean };

export function Options({ label, trigger, items, align = "end", className = "icon-btn" }: {
  label: string; trigger: ReactNode; items: Option[]; align?: "start" | "end"; className?: string;
}) {
  return <Menu.Root modal={false}>
    <Menu.Trigger type="button" className={className} aria-label={label} title={label}>{trigger}</Menu.Trigger>
    <Menu.Portal>
      <Menu.Content className="dropdown" align={align} sideOffset={6} collisionPadding={12}
        onCloseAutoFocus={event => {
          if (document.querySelector('[role="dialog"]')) event.preventDefault();
        }}>
        {items.map(({ label, icon: Icon, action, danger, selected }) =>
          <Menu.Item key={label} className={danger ? "danger" : ""} onSelect={action}>
            {Icon && <Icon size={16} />} {label} {selected && <Check className="push" size={16} />}
          </Menu.Item>)}
      </Menu.Content>
    </Menu.Portal>
  </Menu.Root>;
}

export function ProjectSelect({ value, onChange, onCreate }: { value: string; onChange: (value: string) => void; onCreate?: () => void }) {
  const { data } = useWorkspace();
  return <label>Project<span className="select-wrap">
    <select aria-label="Project" value={value} onChange={e => e.target.value === "__create" ? onCreate?.() : onChange(e.target.value)}>
      <option value="">No project</option>
      {onCreate && <option value="__create">+ Create new project</option>}
      {data.projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
    </select>
    <ChevronDown size={16} />
  </span></label>;
}

export function Empty({ icon: Icon, title, hint, action, add }: {
  icon: LucideIcon; title: string; hint: string; action?: string; add?: () => void;
}) {
  return <div className="empty">
    <Icon size={26} /><h3>{title}</h3><p>{hint}</p>
    {action && add && <button className="secondary" onClick={add}><Plus size={16}/>{action}</button>}
  </div>;
}
