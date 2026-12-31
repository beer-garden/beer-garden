import { IconProp } from "@fortawesome/fontawesome-svg-core";
import {
  faBars,
  faGears,
  faPlay,
  faRefresh,
  faStop,
  faTrash,
} from "@fortawesome/free-solid-svg-icons";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  Box,
  ButtonGroup,
  Chip,
  Divider,
  Menu,
  MenuItem,
  Stack,
  Tooltip,
} from "@mui/material";
import { grey } from "@mui/material/colors";
import React, { RefObject, useEffect, useMemo, useRef, useState } from "react";

import AccessButton from "../components/AccessButton";
import InstanceCancelDeleteDialog from "../components/InstanceCancelDeleteRequestsDialog";
import InstanceManageQueueDialog from "../components/InstanceManageQueueDialog";
import InstanceShowLogsDialog from "../components/InstanceShowLogsDialog";
import { Instance, Runner, System } from "../models/brewtils-types";
import { Config, PermissionCheck } from "../models/models";
import { RequestCommand, RequestItem, TourStepProps } from "../models/models";
import { useConfirmDialog } from "../providers/ConfirmDialogProvider";
import { useSnackbar } from "../providers/SnackbarProvider";
import { StartInstance, StopInstance } from "../services/instance_service";
import { checkPermission } from "../services/permission_service";
import { DeleteSystem, ReloadSystem } from "../services/system_service";
import {
  AddTourStep,
  ClearTourSteps,
  GenerateTourProps,
} from "../services/tour_service";
import { GetSeverity } from "../services/util_service";
import InstanceStatusHistoryDialog from "./InstanceStatusHistoryDialog";
import PluginFileManager from "./PluginFileManager";
import SystemForceDeleteDialog from "./SystemForceDeleteDialog";

interface SystemCardProps {
  system: System;
  selectedGarden?: string;
  config: Config;
  tourStepsRef?: RefObject<Array<TourStepProps>>;
  addRequestItem: (itemParams?: Partial<RequestItem>) => void;
  associatedRunners: Runner[];
}

function SystemCard({
  system,
  selectedGarden,
  config,
  tourStepsRef,
  addRequestItem,
  associatedRunners,
}: SystemCardProps) {
  const showSnackbar = useSnackbar();
  const showConfirmDialog = useConfirmDialog();

  const [forceDeleteVisible, setForceDeleteVisible] = useState<boolean>(false);
  const closeForceDeleteDialog = () => setForceDeleteVisible(false);
  const forceDeleteError = useRef<string>("");

  const [instanceMenuAnchor, setInstanceMenuAnchor] = useState<
    HTMLElement | undefined
  >(undefined);
  const instanceMenuOpen = Boolean(instanceMenuAnchor);
  const handleInstanceMenuOpen = (
    event: React.MouseEvent<HTMLButtonElement>,
  ) => {
    setInstanceMenuAnchor(event.currentTarget);
  };
  const handleInstanceMenuClose = () => {
    setInstanceMenuAnchor(undefined);
  };

  const [logsVisible, setLogsVisible] = useState(false);
  const closeLogsDialog = () => setLogsVisible(false);
  const [queueVisible, setQueueVisible] = useState(false);
  const closeQueueDialog = () => setQueueVisible(false);
  const [cancelDeleteVisible, setCancelDeleteVisible] = useState(false);
  const closeCancelDeleteDialog = () => setCancelDeleteVisible(false);
  const [statusHistoryVisible, setStatusHistoryVisible] = useState(false);
  const closeStatusHistoryDialog = () => setStatusHistoryVisible(false);
  const [pluginFileManagerVisible, setPluginFileManagerVisible] =
    useState(false);

  const tourUuid = system.id;
  const tourPrefix = "system_summary";

  const startInstancesTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: "Start All Instances",
    content: "Start all instances for the selected system",
    layer: "COMPONENT",
    pos: 0,
  };

  const stopInstancesTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: "Stop All Instances",
    content: "Stop all instances for the selected system",
    layer: "COMPONENT",
    pos: 1,
  };

  const restartSystemTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: "Restart System",
    content: "Restart the selected system",
    layer: "COMPONENT",
    pos: 2,
  };

  const deleteSystemTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: "Delete System",
    content: "Delete the selected system",
    layer: "COMPONENT",
    pos: 3,
  };

  const statusInstanceTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: `Instance Status`,
    content: `Status of individual instance`,
    layer: "COMPONENT",
    pos: 4,
  };

  const nameInstanceTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: `Instance Name`,
    content: `Name of individual instance`,
    layer: "COMPONENT",
    pos: 5,
  };

  const startInstanceTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: `Instance Start`,
    content: `Start individual instance`,
    layer: "COMPONENT",
    pos: 6,
  };
  const stopInstanceTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: `Instance Stop`,
    content: `Stop individual instance`,
    layer: "COMPONENT",
    pos: 7,
  };

  const sortedInstances = useMemo(() => {
    return system.instances?.sort((a, b) =>
      (a.name ?? "").localeCompare(b.name ?? ""),
    );
  }, [system.instances]);

  useEffect(() => {
    if (tourStepsRef === undefined) {
      return;
    }
    ClearTourSteps(tourStepsRef, tourPrefix, tourUuid);

    AddTourStep(tourStepsRef, startInstancesTourStep);
    AddTourStep(tourStepsRef, stopInstancesTourStep);
    AddTourStep(tourStepsRef, restartSystemTourStep);
    AddTourStep(tourStepsRef, deleteSystemTourStep);

    if (system?.instances && system.instances.length > 0) {
      AddTourStep(tourStepsRef, statusInstanceTourStep);
      AddTourStep(tourStepsRef, nameInstanceTourStep);
      AddTourStep(tourStepsRef, startInstanceTourStep);
      AddTourStep(tourStepsRef, stopInstanceTourStep);
    }
    return () => {
      ClearTourSteps(tourStepsRef, tourPrefix, tourUuid);
    };
  }, [system]);

  const statusList = [
    "INITIALIZING",
    "RUNNING",
    "PAUSED",
    "STOPPED",
    "DEAD",
    "UNRESPONSIVE",
    "STARTING",
    "STOPPING",
    "UNKNOWN",
    "AWAITING_SYSTEM",
    "ERROR",
  ] as Array<string>;

  if (!system) {
    return;
  }

  const statusCounts = new Map();

  statusList.forEach((status) => {
    statusCounts.set(status, 0);
  });

  system?.instances?.forEach((instance) => {
    if (instance.status) {
      statusCounts.set(
        instance.status,
        (statusCounts.get(instance.status) || 0) + 1,
      );
    }
  });

  function startSystem(system: System) {
    system.instances?.forEach((instance) => {
      StartInstance(instance, system)
        .then(() => {})
        .catch((error) => {
          showSnackbar({
            severity: "error",
            summary: "Error",
            detail: `Error starting system: ${error}`,
            life: 3000,
          });
        });
    });
  }

  function stopSystem(system: System) {
    system.instances?.forEach((instance) => {
      StopInstance(instance, system)
        .then(() => {})
        .catch((error) => {
          showSnackbar({
            severity: "error",
            summary: "Error",
            detail: `Error stopping system: ${error}`,
            life: 3000,
          });
        });
    });
  }

  function reloadSystem(system: System) {
    ReloadSystem(system)
      .then(() => {})
      .catch((error) => {
        showSnackbar({
          severity: "error",
          summary: "Error",
          detail: `Error reloading system: ${error}`,
          life: 3000,
        });
      });
  }

  function hasRunningInstances(system: System) {
    return system.instances?.some((instance) => {
      return instance.status == "RUNNING";
    });
  }

  function deleteSystem(system: System) {
    const accept = () => {
      DeleteSystem(system)
        .then(() => {
          showSnackbar({
            severity: "info",
            summary: "Confirmation",
            detail: `Deleted system ${system.name}`,
            life: 3000,
          });
        })
        .catch((error) => {
          forceDeleteError.current = error.toString();
          setForceDeleteVisible(true);
        });
    };
    const confirm = () => {
      showConfirmDialog({
        message:
          "Are you sure you want to delete a system with running instances?",
        header: `Confirm Delete ${system.name}`,
        accept,
      });
    };

    if (hasRunningInstances(system)) {
      confirm();
    } else {
      accept();
    }
  }

  function handleStartInstance(instance: Instance, system: System) {
    StartInstance(instance, system)
      .then(() => {})
      .catch((error) => {
        showSnackbar({
          severity: "error",
          summary: "Error",
          detail: `Error starting instance: ${error}`,
          life: 3000,
        });
      });
  }

  function handleStopInstance(instance: Instance, system: System) {
    StopInstance(instance, system)
      .then(() => {})
      .catch((error) => {
        showSnackbar({
          severity: "error",
          summary: "Error",
          detail: `Error stopping instance: ${error}`,
          life: 3000,
        });
      });
  }

  function statusTemplate(instance: Instance) {
    const statusSeverity = GetSeverity(instance.status);

    return (
      <>
        <Tooltip
          title={`Status ${instance.status} for instance ${instance.name} in system ${system.namespace}.${system.name}.${system.version}`}
        >
          <Box component="span" aria-label={undefined}>
            <Chip
              label={instance.status}
              color={statusSeverity}
              {...GenerateTourProps(statusInstanceTourStep)}
              id={`status_${instance.id}`}
            />
          </Box>
        </Tooltip>
      </>
    );
  }

  function instanceNameTemplate(instance: Instance) {
    return (
      <Box
        sx={{ overflowWrap: "break-word", width: "100%" }}
        {...GenerateTourProps(nameInstanceTourStep)}
      >
        {instance.name}
      </Box>
    );
  }

  function instanceIconTemplate(instance: Instance) {
    let label = undefined;
    let icon = undefined;

    if (
      instance?.metadata?.runner_id &&
      instance?.metadata?.runner_id.length > 0
    ) {
      for (const runner of associatedRunners) {
        if (runner.id === instance?.metadata?.runner_id) {
          label = `../${runner.path}`;
          if (runner.dead) {
            label = `Subprocess dead: ../${runner.path}`;
            icon = "skull";
          }
        }
      }
      if (system.local && label === undefined) {
        label = "Unable to find Local Runner";
        icon = "skull";
      }
    }

    if (label === undefined) {
      label = "Externally Managed";
    }

    if (icon === undefined) {
      if (instance.status == "UNRESPONSIVE") {
        icon = "triangle-exclamation";
      } else if (instance.status == "AWAITING_SYSTEM") {
        icon = "hourglass";
      } else if (system.local) {
        icon = "folder-open";
      } else {
        icon = "rss";
      }
    }

    return (
      <>
        <Tooltip title={label}>
          <Box component="span" aria-label={undefined}>
            <FontAwesomeIcon
              id={`ICON_${instance.id}`}
              icon={icon as IconProp}
              role="img"
              aria-label={label}
            />
          </Box>
        </Tooltip>
      </>
    );
  }

  const instanceActions = (instance: Instance) => {
    if (
      !checkPermission(config, "OPERATOR", {
        gardenName: system.garden_name,
        namespace: system.namespace,
        systemName: system.name,
        systemVersion: system.version,
        instanceName: instance.name,
      } as PermissionCheck)
    ) {
      return <></>;
    }

    const permissions = {
      config: config,
      hasGardenName: system.garden_name,
      hasSystemName: system.name,
      hasSystemVersion: system.version,
      hasNamespace: system.namespace,
      hasInstanceName: instance.name,
    };

    const runnerPath = () => {
      for (const runner of associatedRunners) {
        if (runner.id === instance?.metadata?.runner_id) {
          return runner.path;
        }
      }
    };

    return (
      <div>
        <ButtonGroup>
          <AccessButton
            size="small"
            onClick={() => handleStartInstance(instance, system)}
            title={`Start Instance ${instance.name} in ${system.namespace}.${system.name}.${system.version}`}
            {...GenerateTourProps(startInstanceTourStep)}
            {...permissions}
            basic
            permission="PLUGIN_ADMIN"
          >
            <FontAwesomeIcon icon={faPlay} />
          </AccessButton>
          <AccessButton
            size="small"
            onClick={() => handleStopInstance(instance, system)}
            title={`Stop Instance ${instance.name} in ${system.namespace}.${system.name}.${system.version}`}
            {...GenerateTourProps(stopInstanceTourStep)}
            {...permissions}
            basic
            permission="PLUGIN_ADMIN"
          >
            <FontAwesomeIcon icon={faStop} />
          </AccessButton>

          <Menu
            id="instance_menu"
            anchorEl={instanceMenuAnchor}
            open={instanceMenuOpen}
            onClose={handleInstanceMenuClose}
          >
            <MenuItem
              onClick={() => {
                handleInstanceMenuClose();
                addRequestItem({
                  type: "REQUEST",
                  requestCommandInput: {
                    namespace: system.namespace,
                    systemName: system.name,
                    version: system.version,
                    instance: instance.name,
                  } as RequestCommand,
                });
              }}
            >
              Create Requests
            </MenuItem>
            {checkPermission(config, "PLUGIN_ADMIN", {
              gardenName: system.garden_name,
              namespace: system.namespace,
              systemName: system.name,
              systemVersion: system.version,
              instanceName: instance.name,
            } as PermissionCheck) && (
              <>
                <MenuItem
                  onClick={() => {
                    handleInstanceMenuClose();
                    setLogsVisible(true);
                  }}
                >
                  Show Logs
                </MenuItem>
                <MenuItem
                  onClick={() => {
                    handleInstanceMenuClose();
                    setQueueVisible(true);
                  }}
                >
                  Manage Queue
                </MenuItem>
                <MenuItem
                  onClick={() => {
                    handleInstanceMenuClose();
                    setCancelDeleteVisible(true);
                  }}
                >
                  Cancel/Delete Requests
                </MenuItem>
                <MenuItem
                  onClick={() => {
                    handleInstanceMenuClose();
                    setStatusHistoryVisible(true);
                  }}
                >
                  Show Status History
                </MenuItem>
              </>
            )}
            {checkPermission(config, "GARDEN_ADMIN", {
              gardenName: system.garden_name,
              namespace: system.namespace,
              systemName: system.name,
              systemVersion: system.version,
              instanceName: instance.name,
            } as PermissionCheck) &&
              runnerPath() && (
                <MenuItem
                  onClick={() => {
                    handleInstanceMenuClose();
                    setPluginFileManagerVisible(true);
                  }}
                >
                  Manage Plugin Files {runnerPath()}
                </MenuItem>
              )}
          </Menu>
          <InstanceShowLogsDialog
            instance={instance}
            system={system}
            isVisible={logsVisible}
            onClose={closeLogsDialog}
          />
          <InstanceManageQueueDialog
            instance={instance}
            system={system}
            isVisible={queueVisible}
            onClose={closeQueueDialog}
          />
          <InstanceCancelDeleteDialog
            instance={instance}
            system={system}
            isVisible={cancelDeleteVisible}
            onClose={closeCancelDeleteDialog}
          />
          <InstanceStatusHistoryDialog
            instance={instance}
            system={system}
            isVisible={statusHistoryVisible}
            onClose={closeStatusHistoryDialog}
          />
          {pluginFileManagerVisible && (
            <PluginFileManager
              config={config}
              pluginFolder={runnerPath()}
              isVisible={pluginFileManagerVisible}
              onClose={() => {
                setPluginFileManagerVisible(false);
              }}
            />
          )}
          <AccessButton
            size="small"
            title={`Admin Tools for ${instance.name} in ${system.namespace}.${system.name}.${system.version}`}
            onClick={handleInstanceMenuOpen}
            {...permissions}
            permission="OPERATOR"
            basic
          >
            <FontAwesomeIcon icon={faBars} />
          </AccessButton>
        </ButtonGroup>
      </div>
    );
  };

  const permissions = {
    config: config,
    hasGardenName: system.garden_name,
    hasSystemName: system.name,
    hasSystemVersion: system.version,
    hasNamespace: system.namespace,
  };
  return (
    <>
      <SystemForceDeleteDialog
        system={system}
        error={forceDeleteError.current}
        isVisible={forceDeleteVisible}
        onClose={closeForceDeleteDialog}
      />
      <Box
        sx={{
          border: "1px solid",
          borderColor: grey[300],
          m: 0,
          overflow: "hidden",
          borderRadius: 2,
        }}
      >
        <Box sx={{ bgcolor: "primary.main" }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, p: 2 }}>
            <FontAwesomeIcon
              icon={system.icon_name ? (system.icon_name as IconProp) : faGears}
              aria-hidden="true"
            />
            <Box component="span" sx={{ maxWidth: "20rem", fontWeight: 600 }}>
              {selectedGarden === system.namespace
                ? ""
                : `${system.namespace} / `}
              {system.name} ({system.version})
            </Box>
          </Box>
        </Box>
        <Divider />
        <Box sx={{ p: 2 }}>
          <Box sx={{ mb: 2 }}>
            <Box sx={{ minHeight: "40px", float: "right", marginLeft: "2px" }}>
              <ButtonGroup>
                <AccessButton
                  size="small"
                  title={`Start System ${system.namespace}.${system.name}.${system.version}`}
                  onClick={() => startSystem(system)}
                  {...GenerateTourProps(startInstancesTourStep)}
                  {...permissions}
                  permission="PLUGIN_ADMIN"
                  basic
                >
                  <FontAwesomeIcon icon={faPlay} />
                </AccessButton>
                <AccessButton
                  size="small"
                  title={`Stop System ${system.namespace}.${system.name}.${system.version}`}
                  onClick={() => stopSystem(system)}
                  sx={{ mr: 2 }}
                  {...GenerateTourProps(stopInstancesTourStep)}
                  {...permissions}
                  permission="PLUGIN_ADMIN"
                  basic
                >
                  <FontAwesomeIcon icon={faStop} />
                </AccessButton>
              </ButtonGroup>
              <ButtonGroup>
                <AccessButton
                  size="small"
                  title={`Reload configuration for System ${system.namespace}.${system.name}.${system.version}`}
                  onClick={() => reloadSystem(system)}
                  {...GenerateTourProps(restartSystemTourStep)}
                  {...permissions}
                  permission="PLUGIN_ADMIN"
                  basic
                >
                  <FontAwesomeIcon icon={faRefresh} />
                </AccessButton>

                <AccessButton
                  size="small"
                  title={`Delete System ${system.namespace}.${system.name}.${system.version}`}
                  onClick={() => deleteSystem(system)}
                  {...GenerateTourProps(deleteSystemTourStep)}
                  {...permissions}
                  permission="PLUGIN_ADMIN"
                  basic
                >
                  <FontAwesomeIcon icon={faTrash} />
                </AccessButton>
              </ButtonGroup>
            </Box>

            <Box component="span">{system.description}</Box>
            <Divider sx={{ my: 2, clear: "right" }} />
          </Box>
          <Stack divider={<Divider />} spacing={2}>
            {sortedInstances?.map((instance: Instance) => (
              <div key={JSON.stringify(instance)}>
                <Stack
                  direction="row"
                  sx={{
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "space-between",
                    alignItems: "center",
                  }}
                >
                  <Box>{instanceIconTemplate(instance)}</Box>
                  <Box>{statusTemplate(instance)}</Box>
                  <Box sx={{ width: "30%", textAlign: "center" }}>
                    {instanceNameTemplate(instance)}
                  </Box>
                  <Box>{instanceActions(instance)}</Box>
                </Stack>
              </div>
            ))}
          </Stack>
        </Box>
      </Box>
    </>
  );
}

export default SystemCard;
