declare module "cloudflare:workers" {
  export const env: {
    DB: D1Database;
    EVIDENCE: R2Bucket;
    [key: string]: unknown;
  };
}

type Fetcher = {
  fetch(request: Request): Promise<Response>;
};

type D1PreparedStatement = {
  bind(...values: unknown[]): D1PreparedStatement;
  run(): Promise<unknown>;
  all<T = Record<string, unknown>>(): Promise<{ results: T[] }>;
  first<T = Record<string, unknown>>(): Promise<T | null>;
};

type D1Database = {
  prepare(sql: string): D1PreparedStatement;
  batch<T = unknown>(statements: D1PreparedStatement[]): Promise<T[]>;
};

type R2Bucket = {
  put(key: string, value: ArrayBuffer, options?: unknown): Promise<unknown>;
};
