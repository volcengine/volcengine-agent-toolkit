# Volcengine MCP Tools

[中文](./README.md)

## Tool reference

See [Remote MCP](../../README_en.md#remote-mcp) for the hosted connection, OAuth, and the four modes.

| Tool | Purpose | Main inputs |
|---|---|---|
| `search_api` | Searches the official public API catalog by keyword or natural-language task. Returns the action, service, version, description, and score. Use `NextOffset` for the next page. | Required `query`. Optional `limit`, `offset`. |
| `list_services` | Lists products and their service codes supported by the CLI. Use it to browse products if the search finds no match. | No inputs. |
| `list_apis` | Lists the API actions supported by the CLI for a service. | Required `service`. |
| `get_api_parameters` | Returns request parameters, types, required fields, and an example for a supported API. | Required `service`, `api`. |
| `call_api` | Executes one supported OpenAPI call as the authorized identity. IAM permissions and the selected mode apply. | Required `service`, `api`. Pass a `parameters` object and `region` as needed. |
| `run_script` | Runs Python in a hosted sandbox to orchestrate several OpenAPI calls with loops, branching, pagination, data processing, and bounded concurrency. Returns the script result and a per-call log. Available when enabled on the server. | Required `code`. Optional `args`, `max_calls`, `max_concurrency`, `timeout_seconds`, `call_timeout_seconds`. |
| `search_docs` | Searches public Volcengine documentation and returns titles, URLs, and relevance snippets. | Required `query`. Optional `limit` (1–50) and `snippet_length`. |
| `fetch_docs` | Reads a document URL returned by `search_docs`; legacy numeric URLs are also supported. To page through longer articles by Unicode character index, pass the returned `url` and `next_start_index` as the next `start_index`. | Required `url`. Optional `start_index` and `max_length` (1–30000). |

### Typical workflow

1. Find the service code and action with `search_api`. If the search fails or finds no suitable match, use `list_services` and `list_apis`.
2. Use `get_api_parameters` to check request parameters and required fields. `call_api` uses the CLI's built-in service version. The public catalog may list other versions.
3. Use `call_api` for one call or `run_script` for pagination, batching, or aggregation. Scripts use the Python standard library and support top-level `await`. Invoke APIs with `await call_api(service, api, parameters, region)` and assign a JSON-serializable value to `result`.

In `confirm` mode, both `call_api` and `run_script` accept an optional `yes` parameter. The agent omits it
initially and adds `yes: true` for one unchanged retry only after the call is held by a confirmation
rule and you approve that operation. A script stops at the first call that requires confirmation.
Approval covers the entire script. Before rerunning it, check the call log for successful calls and
calls with unknown outcomes because they may execute again.

## Ark image and video tools

The `volcengine-ark-mcp` server bundled with the `volcengine-core` plugin provides the tools below. See
[Ark image and video generation](../../README_en.md#ark-image-and-video-generation) for the connection,
the API key, and host setup.

Image generation returns results directly. Every video tool creates an asynchronous task and returns a
`task_id`; query it with `get_task`. Inputs keep the request fields of the Ark generation APIs, so
`content`, `role`, `resolution`, `ratio`, and `duration` mean what they mean in the Ark API. The tool
descriptions the agent reads are written in Chinese.

| Tool | Purpose | Main inputs |
|---|---|---|
| `list_available_models` | Returns the image and video models that Agent Plan supports with their task types, reference limits, resolutions, ratios, durations, output formats, and quota coefficients. The content comes from the official Ark documentation; whether your key can call a model is decided when you submit. | Optional `modality`. |
| `generate_image` | Text-to-image and image-to-image (style changes, multi-image fusion, marked local edits), plus layer decomposition, transparent backgrounds, image sets, and web search where the model supports them. Returns image URLs directly. | Required `model`. Usually `prompt`; optional `image`, `size`, `output_format`, `sequential_image_generation`, and the other fields of the Ark image API. |
| `generate_video` | Creates a video from a text prompt only. It accepts no image, video, or audio material. | Required `model`, `content` (one `text` item). Optional `resolution`, `ratio`, `duration`, `generate_audio`, `seed`, `return_last_frame`, `draft`, and other video fields. |
| `generate_video_from_frames` | Animates one image as the exact first frame, or moves from a first frame to a last frame. The images are strict frame constraints, not appearance references. | Required `model`, `content`: a `text` item and one `image_url` with `role=first_frame`, plus at most one with `role=last_frame`. Same optional fields. |
| `generate_video_from_reference` | Creates a new video that takes appearance, motion, camera movement, style, or rhythm from reference images, videos, and audio. The prompt refers to them as "image 1", "video 1", "audio 1" in the order passed. | Required `model`, `content`: `text` plus items with `role=reference_image`, `reference_video`, or `reference_audio`. Same optional fields. |
| `edit_video` | Edits an existing video: replace a subject, add or remove objects, change the style, or change or remove the sound. The output roughly keeps the source's frame and length. | Required `model`, `content`: a prompt that states the edit, and the source video first with `role=reference_video` (4–30 seconds). Optional reference images and audio. |
| `extend_video` | Creates a new segment after the end (or before the start) of a source video. The result usually contains only the new segment; `duration` is the length of that segment. | Required `model`, `content`: a prompt that states the direction and content, and the source video with `role=reference_video` (4–30 seconds). Optional `duration`. |
| `generate_video_from_draft` | The second step of draft mode: creates the 1080p or 4k final video from a confirmed 480p draft task (created with `draft=true` and succeeded). The prompt, materials, duration, and ratio carry over from the draft. | Required `content` (one `draft_task` item with the draft's `task_id`), `resolution`. Optional `model`, `output_format`, and others. |
| `get_task` | Returns the status of a video task and, once it succeeds, the video URL, last-frame URL, duration, resolution, and ratio. | Required `task_id`. Optional `wait_seconds` (up to 50) to wait for a state change before returning. |
| `list_tasks` | Lists the video tasks of the current API key, newest first. Use it to recover a lost `task_id` or to check whether a timed-out submission created a task. | Optional `page_num`, `page_size`, `status`, `task_ids`, `model`. |
| `cancel_task` | Cancels a task that is still `queued`. Cancelled tasks are not billed. Running tasks cannot be cancelled. | Required `task_id`. |
| `delete_task` | Deletes the record of a finished task (`succeeded`, `failed`, `expired`, or `cancelled`). This cannot be undone, and the task and its links can no longer be queried. | Required `task_id`. |

### Materials

- Images: a public URL or `data:image/<format>;base64,…`. The video tools also accept an asset ID (`asset://…`).
- Videos: a public URL or an asset ID (`asset://…`). Base64 is not accepted.
- Audio: a public URL, `data:audio/<format>;base64,…`, or an asset ID.

Ark downloads every URL itself, so presigned object-storage links work while they are valid. A local
file path does not work.

### Generation workflow

1. Call `list_available_models`, choose a model, and check its resolutions, ratios, durations, and
   reference limits.
2. For images, call `generate_image`. For videos, choose the tool by intent: text only, exact frames,
   references, editing, or extending.
3. Poll a video task with `get_task` and `wait_seconds` until it reaches `succeeded` or `failed`.
4. Download the results promptly. Image and video links expire after 24 hours.

Ark validates parameters when a request is submitted. A rejected request creates no task and is not
billed. Generation calls are not idempotent: after a timeout, check `list_tasks` for a created task
before you retry.

### Troubleshooting

The server accepts only a Volcengine Ark **Agent Plan** API key. The gateway in front of the server
checks only that an `X-Api-Key` header is present, so a wrong key usually shows up on the first tool
call, not at connection time.

| What you see | Cause | Fix |
|---|---|---|
| A tool call returns `AuthenticationError：The API key format is incorrect.`, followed by a hint that an Agent Plan key is required, while the server shows as connected | The client sent something that is not a valid key. Claude Code sends the literal text `${ARK_API_KEY}` when the variable is not set. Other keys, such as Coding Plan keys, are rejected the same way. | Set `ARK_API_KEY` to an Agent Plan key in the environment that starts the host and open a new session. |
| Codex has no `volcengine-ark-mcp` tools and prints no error that names the server | `ARK_API_KEY` is not set, so Codex sends no header and the gateway rejects the connection with HTTP 401. | Set `ARK_API_KEY` and start a new Codex session. |
| A request without the header gets HTTP 401 `{"error":"invalid_api_key","error_description":"请配置 X-Api-Key"}` | The client did not send `X-Api-Key`. | Configure the header as shown in the README. |
