import { sourceKey, sources } from "./activity";

export function SourceLabel({ source }: { source: string }) {
  const key = sourceKey(source);
  return (
    <span className={`source-label source-${key}`}>
      {sources.find(([id]) => id === key)?.[1] ?? source}
    </span>
  );
}
