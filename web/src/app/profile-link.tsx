"use client";

import NextLink from "next/link";
import { usePathname } from "next/navigation";
import type { ComponentProps } from "react";
import { profileFromPath, profilePath } from "./profile-routing";

export default function ProfileLink(props: ComponentProps<typeof NextLink>) {
  const pathname = usePathname();
  const profile = profileFromPath(pathname);
  const href = typeof props.href === "string" && props.href.startsWith("/") && !props.href.startsWith("//") && profile
    ? profilePath(profile, props.href)
    : props.href;
  return <NextLink {...props} href={href} />;
}
