export interface UserProfile {
  id: string
  email: string
}

export interface SourceChunk {
  chunk_id: string
  document_id: string
  filename: string
  chunk_index: number
  similarity: number
  content: string
  metadata: Record<string, string | number>
}

export interface UploadResponse {
  document_id: string
  filename: string
  chunks_created: number
  message: string
}

export interface MetadataFilters {
  source?: string
  file_type?: string
  page?: number
  slide?: number
  sheet?: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  thinking?: boolean
  error?: boolean
  /** null/undefined means the sources have not arrived yet. */
  sources?: SourceChunk[] | null
  usedContext?: boolean
}
