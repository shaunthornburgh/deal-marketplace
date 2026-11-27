import { FetchError } from 'ofetch'

export function useApi() {
  const { apiBase } = useRuntimeConfig().public
  return $fetch.create({ baseURL: apiBase, credentials: 'include' })
}

export function errorStatus(error: unknown): number | undefined {
  return error instanceof FetchError ? error.statusCode : undefined
}

export function errorDetail(error: unknown): string | undefined {
  if (error instanceof FetchError && typeof error.data?.detail === 'string') {
    return error.data.detail
  }
  return undefined
}

export const UNEXPECTED_ERROR = 'Something went wrong, please try again.'
