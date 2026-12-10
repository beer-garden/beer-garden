import {
  Box,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormLabel,
  TextField,
} from "@mui/material";
import { ChangeEvent, useState } from "react";

import AccessButton from "./AccessButton";

function PluginFileManagerFolder({
  folderPath,
  isVisible = false,
  onClose,
}: {
  folderPath: string;
  isVisible: boolean;
  onClose: () => void;
}) {
  const [folderName, setFolderName] = useState<string>("");

  function handleSubmit() {
    console.log(folderName);
  }

  return (
    <Dialog
      data-testid="modify-folder-dialog"
      open={isVisible}
      onClose={onClose}
      fullWidth={true}
      maxWidth="md"
      aria-labelledby="modify-folder-dialog-title"
    >
      <DialogTitle id="modify-folder-dialog-title">Create Folder</DialogTitle>
      <DialogContent dividers>
        <p>Current Dir: {folderPath}</p>
        {/* {alert && (
          <Alert
            sx={{ mb: 1 }}
            severity={alert.severity}
            onClose={handleDismissAlert}
          >
            {alert.detail}
          </Alert>
        )} */}
        <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
          <FormLabel sx={{ fontWeight: "bold" }} htmlFor="folderName">
            Name
          </FormLabel>
          <TextField
            required
            id="folderName"
            type="text"
            sx={{ mb: 1 }}
            value={folderName}
            // disabled={disabled}
            onChange={(e: ChangeEvent<HTMLInputElement>) =>
              setFolderName(e.target.value)
            }
          />
        </Box>
      </DialogContent>
      <DialogActions>
        <>
          <AccessButton onClick={onClose} label="Close">
            Close
          </AccessButton>
          <AccessButton
            data-testid={`submit-btn-dialog`}
            color="error"
            onClick={handleSubmit}
            label="Submit"
          >
            Submit
          </AccessButton>
        </>
      </DialogActions>
    </Dialog>
  );
}

export default PluginFileManagerFolder;
