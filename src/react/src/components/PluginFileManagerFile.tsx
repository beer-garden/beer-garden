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

function PluginFileManagerFile({
  folderPath,
  isVisible = false,
  onClose,
}: {
  folderPath: string;
  isVisible: boolean;
  onClose: () => void;
}) {
  const [fileName, setFileName] = useState<string>("");
  const [fileContent, setFileContent] = useState<string>("");

  function handleSubmit() {
    console.log(fileName);
    //TODO: Post contents
    onClose();
  }

  return (
    <Dialog
      data-testid="modify-file-dialog"
      open={isVisible}
      onClose={onClose}
      fullWidth={true}
      maxWidth="md"
      aria-labelledby="modify-file-dialog-title"
    >
      <DialogTitle id="modify-file-dialog-title">Create File</DialogTitle>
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
          <FormLabel sx={{ fontWeight: "bold" }} htmlFor="fileName">
            File Name
          </FormLabel>
          <TextField
            required
            id="fileName"
            type="text"
            sx={{ mb: 1 }}
            value={fileName}
            // disabled={disabled}
            onChange={(e: ChangeEvent<HTMLInputElement>) =>
              setFileName(e.target.value)
            }
          />
          <FormLabel sx={{ fontWeight: "bold" }} htmlFor="fileContent">
            File Contents
          </FormLabel>
          <TextField
            multiline
            fullWidth
            minRows={10}
            id="fileCotnent"
            type="text"
            sx={{ mb: 1 }}
            value={fileContent}
            // disabled={disabled}
            onChange={(e: ChangeEvent<HTMLInputElement>) =>
              setFileContent(e.target.value)
            }
            slotProps={{
              htmlInput: {
                style: {
                  whitespace: "pre",
                  overflowX: "auto",
                  tabSize: 4,
                },
              },
            }}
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

export default PluginFileManagerFile;
