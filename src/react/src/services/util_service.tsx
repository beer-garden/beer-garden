import {
  FontAwesomeIcon,
  FontAwesomeIconProps,
} from "@fortawesome/react-fontawesome";
import { Box, BoxProps } from "@mui/material";
import { RefObject } from "react";

import { Garden, Instance, Runner, System } from "../models/brewtils-types";
import { SeverityGroup, Version } from "../models/models";
import { externalRoutesList } from "./routes_service";
import { UpdatePowerUserMode, UpdateUserDarkMode } from "./user_service";

export const CompareObjects = (obj1: any, obj2: any) => {
  if (obj1 === obj2) return true; // Check if they are the same reference

  if (typeof obj1 !== typeof obj2) return false; // Check if they are of the same type

  if (
    typeof obj1 !== "object" ||
    obj1 === null ||
    typeof obj2 !== "object" ||
    obj2 === null
  ) {
    return false; // Check if both are objects and not null
  }

  const keys1 = Object.keys(obj1);
  const keys2 = Object.keys(obj2);

  if (keys1.length !== keys2.length) return false; // Must have the same number of keys

  // Does not validate order of elements
  if (Array.isArray(obj1) && Array.isArray(obj2)) {
    for (const obj1Value of obj1) {
      if (!obj2.some((obj2Value) => CompareObjects(obj1Value, obj2Value))) {
        return false;
      }
    }
    return true;
  }

  for (const key of keys1) {
    if (!keys2.includes(key) || !CompareObjects(obj1[key], obj2[key])) {
      return false; // Recursively check nested values
    }
  }

  return true;
};

export const GetVersion = async (): Promise<Version> => {
  try {
    const response = await fetch(`${GetBaseURL()}/version`);
    if (!response.ok) {
      // Handle non-OK responses (e.g., 404, 500)
      throw new Error(`HTTP error: Status ${response.status}`);
    }
    const data = (await response.json()) as Version;
    return data;
  } catch (error) {
    // Handle network errors or the error thrown above
    console.error("Error fetching Version:", error);
    throw error; // Re-throw to be handled by the component/hook
  }
};

export const GetBaseURL = (): string => {
  const splitPath = window.location.pathname
    .split("/")
    .filter((path) => path !== "");

  const hopRoutes = [{ pathKey: "", position: 1 }];

  for (const route of externalRoutesList) {
    if (route.path.length > 1 && route.path.includes("/")) {
      const routerPath = route.path.split("/").filter((path) => path !== "");

      if (routerPath.length > 0) {
        hopRoutes.push({ pathKey: routerPath[0], position: routerPath.length });
      }
    }
  }

  if (splitPath.length === 0) {
    return "";
  }

  let prefixPath = splitPath;

  for (const hopRoute of hopRoutes) {
    if (splitPath.length > hopRoute.position - 1) {
      if (
        hopRoute.pathKey === splitPath[splitPath.length - hopRoute.position]
      ) {
        prefixPath = splitPath.slice(0, splitPath.length - hopRoute.position);
        break;
      }
    }
  }

  if (prefixPath.length === 0) {
    return "";
  }

  return "/" + prefixPath.join("/");
};

export const GetSeverity = (
  status?: string,
):
  | "default"
  | "primary"
  | "secondary"
  | "error"
  | "info"
  | "success"
  | "warning" => {
  switch (status?.toUpperCase()) {
    case "RUNNING": // Instance
    case "HEALTHY": // Connection (Summary)
    case "PUBLISHING": // Connection
    case "RECEIVING": // Connection
    case "SUCCESS": // Request
      return "success";
    case "PAUSED": // Instance
    case "STOPPED": // Instance
      return "info";
    case "INITIALIZING": // Instance
    case "STARTING": // Instance
    case "STOPPING": // Instance
    case "AWAITING_SYSTEM": // Instance
    case "DISABLED": // Connection
      return "warning";
    case "DEAD": // Instance
    case "MISSING_RUNNER": // Conditional Instance Runner Status
    case "UNASSOCIATED_RUNNER": // Runner Status
    case "UNRESPONSIVE": // Connection, Instance
    case "UNKNOWN": // Connection, Instance
    case "ERROR": // Connection, Instance, Request
    case "CANCELED": // Request
    case "INVALID": // Request
    case "NOT_CONFIGURED": // Connection
    case "MISSING_CONFIGURATION": // Connection
    case "CONFIGURATION_ERROR": // Connection
    case "UNREACHABLE": // Connection
      return "error";
    default:
      return "error";
  }
};

export const ClearThemes = () => {
  ChangeTheme(false);
};

export const ChangeTheme = (dark?: boolean) => {
  if (dark === undefined) {
    dark = localStorage.getItem("user_theme") === "dark";
  } else {
    localStorage.setItem("user_theme", dark ? "dark" : "light");
  }

  UpdateUserDarkMode(dark).catch((error) => {
    console.error("Error updating user dark mode:", error);
  });
};

export const ChangePowerUser = (powerUser?: boolean) => {
  if (powerUser === undefined) {
    powerUser = localStorage.getItem("user_advanced") === "true";
  } else {
    localStorage.setItem("user_advanced", powerUser.toString());
  }

  UpdatePowerUserMode(powerUser).catch((error) => {
    console.error("Error updating power user mode:", error);
  });
};

const getInstanceStatus = (
  instance: Instance,
  associatedRunners: RefObject<Runner[] | undefined>,
): string => {
  if (instance.metadata?.runner_id && associatedRunners.current) {
    for (const runner of associatedRunners.current) {
      if (runner.id === instance.metadata?.runner_id) {
        if (runner.dead) {
          return "DEAD";
        }
        return instance.status ?? "UNKNOWN";
      }
    }
  }
  return "MISSING_RUNNER";
};

export const GenerateStatusCounts = (
  gardenRef: RefObject<Garden | undefined>,
  associatedRunners: RefObject<Runner[] | undefined>,
  garden: Garden,
  systems: System[] | undefined,
) => {
  // Pre Sort statuses to ensure consistent ordering in the UI
  const statusCounts = new Map([
    // Severity success
    ["RUNNING", 0],
    // Severity info
    ["PAUSED", 0],
    ["STOPPED", 0],
    // Severity warning
    ["INITIALIZING", 0],
    ["STARTING", 0],
    ["STOPPING", 0],
    ["AWAITING_SYSTEM", 0],
    // Severity danger
    ["DEAD", 0],
    ["UNRESPONSIVE", 0],
    ["UNKNOWN", 0],
    ["ERROR", 0],
    ["UNASSOCIATED_RUNNER", 0],
  ]);

  if (systems && systems.length > 0) {
    for (const system of systems.filter(
      (sys) => sys.garden_name === garden.name,
    )) {
      system?.instances?.forEach((instance: Instance) => {
        if (instance.status) {
          if (!system.local || associatedRunners?.current === undefined) {
            statusCounts.set(
              instance.status,
              (statusCounts.get(instance.status) || 0) + 1,
            );
          } else {
            const status = getInstanceStatus(instance, associatedRunners);
            statusCounts.set(status, (statusCounts.get(status) || 0) + 1);
          }
        }
      });
    }
  }

  if (
    gardenRef?.current &&
    garden.name === gardenRef.current.name &&
    associatedRunners?.current &&
    associatedRunners.current.length > 0
  ) {
    for (const runner of associatedRunners.current) {
      let isUnassociated = true;
      if (systems) {
        if (
          systems.some((system) => {
            if (system.instances) {
              return system.instances.some(
                (instance) => instance?.metadata?.runner_id === runner.id,
              );
            }
            return false;
          })
        ) {
          isUnassociated = false;
        }
      }
      if (isUnassociated) {
        statusCounts.set(
          "UNASSOCIATED_RUNNER",
          (statusCounts.get("UNASSOCIATED_RUNNER") || 0) + 1,
        );
      }
    }
  }

  const groupCounts = [] as Array<SeverityGroup>;

  groupCounts.push({
    severity: "success",
    count: statusCounts.get("RUNNING") || 0,
    summary: [{ status: "RUNNING", count: statusCounts.get("RUNNING") || 0 }],
  });

  groupCounts.push({
    severity: "info",
    count:
      (statusCounts.get("PAUSED") || 0) + (statusCounts.get("STOPPED") || 0),
    summary: [
      { status: "PAUSED", count: statusCounts.get("PAUSED") || 0 },
      { status: "STOPPED", count: statusCounts.get("STOPPED") || 0 },
    ],
  });

  groupCounts.push({
    severity: "warning",
    count:
      (statusCounts.get("INITIALIZING") || 0) +
      (statusCounts.get("STARTING") || 0) +
      (statusCounts.get("STOPPING") || 0) +
      (statusCounts.get("AWAITING_SYSTEM") || 0),
    summary: [
      { status: "INITIALIZING", count: statusCounts.get("INITIALIZING") || 0 },
      { status: "STARTING", count: statusCounts.get("STARTING") || 0 },
      { status: "STOPPING", count: statusCounts.get("STOPPING") || 0 },
      {
        status: "AWAITING_SYSTEM",
        count: statusCounts.get("AWAITING_SYSTEM") || 0,
      },
    ],
  });

  groupCounts.push({
    severity: "error",
    count:
      (statusCounts.get("DEAD") || 0) +
      (statusCounts.get("UNRESPONSIVE") || 0) +
      (statusCounts.get("UNKNOWN") || 0) +
      (statusCounts.get("ERROR") || 0) +
      (statusCounts.get("UNASSOCIATED_RUNNER") || 0),
    summary: [
      { status: "DEAD", count: statusCounts.get("DEAD") || 0 },
      { status: "UNRESPONSIVE", count: statusCounts.get("UNRESPONSIVE") || 0 },
      { status: "UNKNOWN", count: statusCounts.get("UNKNOWN") || 0 },
      { status: "ERROR", count: statusCounts.get("ERROR") || 0 },
      {
        status: "UNASSOCIATED_RUNNER",
        count: statusCounts.get("UNASSOCIATED_RUNNER") || 0,
      },
    ],
  });

  return groupCounts;
};

export const getErrorCode = (errorMsg: string) => {
  if (errorMsg) {
    const regex = /HTTP error: Status (\d+)/;
    if (regex.test(errorMsg)) {
      const match = errorMsg.match(regex);
      if (match) {
        return parseInt(match[1]);
      }
    }
  }
};

export const FAIcon = ({
  component = "span",
  ...props
}: BoxProps & FontAwesomeIconProps) => {
  return (
    <Box
      component={component}
      {...props}
      aria-label={undefined}
      id={undefined}
      title={undefined}
      role={undefined}
    >
      <FontAwesomeIcon {...props} />
    </Box>
  );
};

export const GetBreadcrumbs = (dir: string) => {
  // This needs to handle plugins and /plugins
  const segments = dir.split("/").filter((name) => name !== "");

  return segments.map((name, index) => {
    const path = segments.slice(0, index + 1).join("/");
    const fullPath = dir.startsWith("/") ? "/" + path : path;

    return {
      name,
      fullPath,
    };
  });
};

export const GetFileNameFromPath = (path: string) => {
  const lastIndex = path.lastIndexOf("/");
  return lastIndex !== -1 ? path.slice(lastIndex + 1) : "";
};

export const CreateUniqueFileFolderName = (
  files: Array<string>,
  folderFileName: string,
) => {
  const src = folderFileName;
  let dest = src;
  let counter = 1;
  const lastIndex = dest.lastIndexOf(".");
  const basename = lastIndex !== -1 ? dest.slice(0, lastIndex) : dest;
  const suffix = lastIndex !== -1 ? dest.slice(lastIndex) : "";

  while (files.some((fileName) => fileName == dest)) {
    dest = `${basename}_${counter}${suffix}`;
    counter += 1;
  }

  return dest;
};
