// Plain, serialisable description of each vehicle / walker template: what the
// simulation needs to pick and size agents. The GPU side (instanced meshes,
// buffers) stays in templates.ts on the main thread; the traffic worker only
// ever sees these.

export type TemplateKind =
  | "auto"
  | "car"
  | "scooter"
  | "bike"
  | "bus"
  | "walker"
  | "dog"
  | "cow";

export interface TemplateInfo {
  name: string;
  kind: TemplateKind;
  /** Position in TemplateSet.templates (and in the agent snapshot). */
  index: number;
  length: number;
  width: number;
  height: number;
  /** Most instances of this template drawn at once. */
  capacity: number;
}

export interface TemplateCatalog {
  templates: readonly TemplateInfo[];
  byKind: Map<TemplateKind, TemplateInfo[]>;
}

export const catalogOf = (
  templates: readonly TemplateInfo[]
): TemplateCatalog => {
  const byKind = new Map<TemplateKind, TemplateInfo[]>();

  for (const template of templates) {
    const list = byKind.get(template.kind) ?? [];
    list.push(template);
    byKind.set(template.kind, list);
  }

  return { byKind, templates };
};

/** Copies only the plain fields (safe to post to a worker). */
export const templateInfos = (
  templates: readonly TemplateInfo[]
): TemplateInfo[] =>
  templates.map(({ capacity, height, index, kind, length, name, width }) => ({
    capacity,
    height,
    index,
    kind,
    length,
    name,
    width,
  }));
