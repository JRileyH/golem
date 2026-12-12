import type { RouteConfig } from "@react-router/dev/routes";
import { flatRoutes } from "@react-router/fs-routes";

// A file per URL in app/routes/, named the flat-routes way: no route table to edit.
export default flatRoutes() satisfies RouteConfig;
