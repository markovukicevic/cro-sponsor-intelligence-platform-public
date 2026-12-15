import {
  Activity, Baby, Brain, BrainCircuit, Bug, Droplets, Eye, Filter,
  Hand, HeartPulse, Microscope, Ribbon, ShieldPlus, Venus, Wind,
  type LucideIcon,
} from "lucide-react";

// Keep the full set ready as more therapeutic profiles become available.
export const profileIcons = {
  cardiology: HeartPulse,
  neurology: Brain,
  diabetes: Droplets,
  oncology: Ribbon,
  immunology: ShieldPlus,
  respiratory: Wind,
  infectiousDiseases: Bug,
  gastroenterology: Activity,
  nephrology: Filter,
  dermatology: Hand,
  ophthalmology: Eye,
  psychiatry: BrainCircuit,
  womensHealth: Venus,
  pediatrics: Baby,
  medicalDevices: Microscope,
} satisfies Record<string, LucideIcon>;

export const activeProfileIcons = {
  cardiovascular: profileIcons.cardiology,
  diabetes: profileIcons.diabetes,
};
