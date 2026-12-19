import { useQuery } from "@tanstack/react-query";
import { summaryQuery } from "../testset/queries";
import { PipelineFlow } from "./PipelineFlow";

/**
 * The four steps of the search, each with the number that measures it on the
 * held-out photos; the overall numbers are on the accuracy page.
 */
export function PipelineOverview() {
  const summary = useQuery(summaryQuery);
  return <PipelineFlow totals={summary.data} />;
}
