import { createPlugin } from "./plugin-adapter.js";

// OpenCode V2 loads the plain { id, setup } plugin shape. Avoid a runtime SDK
// dependency here: the explicit installer copies this module, not node_modules.
export default createPlugin((definition) => definition);
