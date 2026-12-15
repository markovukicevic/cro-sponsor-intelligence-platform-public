"use client";

import { createContext, useContext } from "react";
import type { Period } from "./activity-period";

export const PeriodContext = createContext<{ period: Period; setPeriod: (period: Period) => void }>({ period: "7", setPeriod: () => {} });
export const usePeriod = () => useContext(PeriodContext);
