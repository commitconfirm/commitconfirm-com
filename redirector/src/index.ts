import mapJson from "../redirect-map.json";
import { redirect, type RedirectMap } from "./redirect";

const map: RedirectMap = mapJson;

export default {
  fetch(request: Request): Response {
    const { status, location } = redirect(request.url, map);
    return new Response(null, {
      status,
      headers: {
        Location: location,
        // A 301 with no freshness information may be cached for good. The term
        // table is not final, so let caches re-check after a day.
        "Cache-Control": "public, max-age=86400",
      },
    });
  },
} satisfies ExportedHandler;
