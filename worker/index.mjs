import { createSite } from "./site.mjs";
import manifest from "../.astro/cms-downloads.json" with { type: "json" };
export default createSite(manifest);
