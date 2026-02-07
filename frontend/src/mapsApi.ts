import { getJson, postForm } from "./api";

export type MapMeta = {
  id: string;
  name: string;
  vendor: string;
  version: number;
  scope: "builtin" | "user";
};

export type TargetMap = Record<string, unknown>;

export async function listMaps(): Promise<MapMeta[]> {
  const res = await getJson<{ maps: MapMeta[] }>("/maps");
  return res.maps;
}

export async function loadMap(id: string): Promise<TargetMap> {
  const res = await getJson<{ map: TargetMap }>(`/maps/${encodeURIComponent(id)}`);
  return res.map;
}

export async function saveMap(name: string, mapObj: TargetMap): Promise<string> {
  const form = new FormData();
  form.append("name", name);
  const blob = new Blob([JSON.stringify(mapObj, null, 2)], { type: "application/json" });
  form.append("map_json", blob, `${name}.json`);
  const res = await postForm<{ id: string }>("/maps/save", form);
  return res.id;
}

export async function deleteMap(id: string): Promise<void> {
  const form = new FormData();
  form.append("map_id", id);
  await postForm("/maps/delete", form);
}

export async function compileMap(mapObj: TargetMap): Promise<{ compiled: any; warnings: string[]; collisions: any[] }> {
  const form = new FormData();
  const blob = new Blob([JSON.stringify(mapObj, null, 2)], { type: "application/json" });
  form.append("map_json", blob, "map.json");
  return await postForm("/maps/compile", form);
}
