import { useQuery } from "@tanstack/react-query";
import { KeyNumbers } from "../testset/KeyNumbers";
import { summaryQuery } from "../testset/queries";
import { PipelineFlow } from "./PipelineFlow";

/**
 * What the search gives a shop, in three numbers, then the four steps behind
 * them, each measured on the same held-out photos.
 */
export function PipelineOverview() {
  const summary = useQuery(summaryQuery);
  return (
    <>
      {summary.data ? <KeyNumbers totals={summary.data} /> : null}
      <PipelineFlow totals={summary.data} />
    </>
  );
}
