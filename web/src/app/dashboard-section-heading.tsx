import type { ReactNode } from "react";
import { Icon, type IconName } from "./dashboard-icon";

export default function DashboardSectionHeading({
  icon,
  children,
  iconAfter = false,
}: {
  icon: IconName;
  children: ReactNode;
  iconAfter?: boolean;
}) {
  return (
    <h2 className={`dashboard-section-heading flex gap-2 text-2xl font-semibold ${iconAfter ? "items-center" : "items-start"}`}>
      {!iconAfter && <Icon name={icon} size={16} />}
      <span>{children}</span>
      {iconAfter && <Icon name={icon} size={16} />}
    </h2>
  );
}
