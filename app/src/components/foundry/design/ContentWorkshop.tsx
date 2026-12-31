import { useEffect, useState } from 'react'
import { useWorkspaceData } from '../../../features/workspace/workspaceDataContext'
import { apiRequest } from '../../../lib/apiClient'
import { Loader } from '../../shared/Loader'
import './contentWorkshop.css'

type Style = Record<string, string>
type Summary = { id: string; title: string; action: string | null }
type Dashboard = { style: Style; assets: string[]; projects: Summary[] }
type Plan = {
  headline: string
  points: { label: string; detail: string; evidence: string }[]
  takeaway: string
}
type Project = Summary & {
  revision: number
  error: string | null
  files: Record<string, string>
  config: { excerpt: string; mode: string; layout: string; seconds: number; style: Style }
  manifest: Plan | null
  script: string | null
}
type Props = { workspace: string; phase: string; study: () => void; knowledge: () => void }
const labels: Style = {
  brand: 'Brand name',
  audience: 'Audience',
  tone: 'Narration tone',
  art: 'Art direction',
  guide: 'Style guide (Markdown)',
  ink: 'Text',
  paper: 'Background',
  accent: 'Accent',
  font: 'Typeface',
}

export function ContentWorkshop({ workspace, phase, study, knowledge }: Props) {
  const base = '/workspaces/' + workspace + '/content'
  const { wikiEntries, refresh } = useWorkspaceData()
  const [data, setData] = useState<Dashboard>()
  const [project, setProject] = useState<Project>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [wiki, setWiki] = useState('')
  const [art, setArt] = useState('')
  const [reference, setReference] = useState('')
  const [reload, setReload] = useState(0)
  const list = base + '?phase=' + phase
  const id = project?.id
  const action = project?.action

  useEffect(() => {
    let live = true
    apiRequest<Dashboard>(list)
      .then((result) => {
        if (live) setData(result)
      })
      .catch((e) => {
        if (live) setError(String(e))
      })
    return () => {
      live = false
    }
  }, [list, reload])

  useEffect(() => {
    if (!action) return
    let live = true
    async function poll() {
      try {
        const next = await apiRequest<Project>(base + '/' + id)
        if (!live) return
        setError('')
        setProject(next)
        if (!next.action && next.files.artifact) void refresh()
        if (next.action) timer = window.setTimeout(poll, 2500)
      } catch (e) {
        if (live) {
          setError(String(e))
          timer = window.setTimeout(poll, 5000)
        }
      }
    }
    let timer = window.setTimeout(poll, 1500)
    return () => {
      live = false
      window.clearTimeout(timer)
    }
  }, [action, id, base, refresh])

  async function request(task: () => Promise<void>) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await task()
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }
  function advance(step: string, edits: object = {}) {
    void request(async () =>
      setProject(
        await apiRequest<Project>(base + '/' + id, {
          method: 'POST',
          body: JSON.stringify({ action: step, revision: project?.revision, ...edits }),
        }),
      ),
    )
  }
  return (
    <>
      <header className="as-console__header">
        <div>
          <div className="as-console__eyebrow">Educational shorts</div>
          <h2>Design Forge</h2>
        </div>
        <div className="kproj-switch" role="tablist" aria-label="Forge Knowledge">
          <button role="tab" aria-selected={false} onClick={study}>
            Study material
          </button>
          <button role="tab" aria-selected={false} onClick={knowledge}>
            Knowledge
          </button>
          <button role="tab" aria-selected className="is-active">
            Content
          </button>
        </div>
      </header>
      <div className="as-console__scroll">
        <div className="shorts">
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          {project ? (
            <>
              <button
                disabled={busy}
                onClick={() => {
                  setProject(undefined)
                  setReload((r) => r + 1)
                  setError('')
                }}
              >
                ← All shorts
              </button>
              <Review
                key={JSON.stringify([project.id, project.manifest, project.script])}
                project={project}
                base={base}
                busy={busy}
                advance={advance}
              />
            </>
          ) : data ? (
            <>
              <details>
                <summary>Workspace style · {data.style.brand}</summary>
                <form
                  onSubmit={(e) => {
                    e.preventDefault()
                    const body = JSON.stringify(Object.fromEntries(new FormData(e.currentTarget)))
                    void request(async () => {
                      const style = await apiRequest<Style>(base + '/style', { method: 'PUT', body })
                      setData({ ...data, style })
                      setNotice('Style saved for future shorts.')
                    })
                  }}
                >
                  <div className="short-grid">
                    {Object.entries(labels).map(([name, label]) => (
                      <label key={name}>
                        {label}
                        {name === 'font' ? (
                          <select name={name} defaultValue={data.style[name]}>
                            {['Arial', 'Georgia', 'monospace'].map((v) => (
                              <option key={v}>{v}</option>
                            ))}
                          </select>
                        ) : name === 'guide' ? (
                          <textarea name={name} defaultValue={data.style[name]} maxLength={4000} />
                        ) : (
                          <input
                            name={name}
                            type={['ink', 'paper', 'accent'].includes(name) ? 'color' : 'text'}
                            defaultValue={data.style[name]}
                            maxLength={200}
                            required
                          />
                        )}
                      </label>
                    ))}
                  </div>
                  <button disabled={busy}>Save workspace style</button>
                </form>
                {data.assets.length > 0 && (
                  <label>
                    Private references
                    <select
                      disabled={busy}
                      defaultValue=""
                      onChange={(e) => {
                        const key = e.target.value
                        setReference('')
                        if (key)
                          void request(async () =>
                            setReference(
                              await apiRequest<string>(base + '/reference?key=' + encodeURIComponent(key)),
                            ),
                          )
                      }}
                    >
                      <option value="">Preview a reference</option>
                      {data.assets.map((k) => (
                        <option key={k}>{k}</option>
                      ))}
                    </select>
                    {reference && <img src={reference} alt="Private style reference" />}
                  </label>
                )}
              </details>
              <div className="short-grid">
                <form
                  onSubmit={(e) => {
                    e.preventDefault()
                    const form = new FormData(e.currentTarget)
                    const body = JSON.stringify({
                      ...Object.fromEntries(form),
                      phase,
                      seconds: Number(form.get('seconds')),
                      wiki_id: wiki || null,
                      icon: art.startsWith('icons/') ? art : null,
                      illustrate: art === 'generate',
                    })
                    void request(async () =>
                      setProject(await apiRequest<Project>(base, { method: 'POST', body })),
                    )
                  }}
                >
                  <h3>New short</h3>
                  <label>
                    Topic
                    <input name="title" maxLength={200} required />
                  </label>
                  <label>
                    Source
                    <select value={wiki} onChange={(e) => setWiki(e.target.value)}>
                      <option value="">Paste an excerpt</option>
                      {wikiEntries
                        .filter((w) => w.workspace_id === workspace)
                        .map((w) => (
                          <option key={w.id} value={w.id}>
                            {w.preferred_label}
                          </option>
                        ))}
                    </select>
                  </label>
                  {!wiki && (
                    <label>
                      Source excerpt
                      <textarea name="excerpt" rows={6} maxLength={16000} required />
                    </label>
                  )}
                  <label>
                    Teaching goal
                    <select name="mode">
                      <option>Understand</option>
                      <option>Solve</option>
                      <option>Memorize</option>
                    </select>
                  </label>
                  <label>
                    Layout
                    <select name="layout">
                      <option>Auto</option>
                      <option>Diagram</option>
                      <option>Panels</option>
                      <option>Table</option>
                    </select>
                  </label>
                  <label>
                    Target seconds
                    <select name="seconds" defaultValue="60">
                      <option>30</option>
                      <option>60</option>
                      <option>90</option>
                    </select>
                  </label>
                  <label>
                    Illustration
                    <select value={art} onChange={(e) => setArt(e.target.value)}>
                      <option value="">Typography only</option>
                      <option value="generate">Generate with Design Image</option>
                      {data.assets
                        .filter((k) => k.startsWith('icons/'))
                        .map((k) => (
                          <option key={k}>{k}</option>
                        ))}
                    </select>
                  </label>
                  <button className="as-console__cta" disabled={busy}>
                    Create draft
                  </button>
                </form>
                <section>
                  <h3>Saved projects</h3>
                  {!data.projects.length && <p>Drafts and finished shorts will appear here.</p>}
                  {data.projects.map((p) => (
                    <button
                      className="short-row"
                      key={p.id}
                      disabled={busy}
                      onClick={() =>
                        void request(async () => setProject(await apiRequest<Project>(base + '/' + p.id)))
                      }
                    >
                      {p.title} {p.action && ' · ' + p.action}
                    </button>
                  ))}
                </section>
              </div>
            </>
          ) : (
            !error && <Loader label="Loading shorts" size="sm" />
          )}
        </div>
      </div>
    </>
  )
}

function Review({
  project: p,
  base,
  busy,
  advance,
}: {
  project: Project
  base: string
  busy: boolean
  advance: (step: string, edits?: object) => void
}) {
  const { files, config } = p
  const [urls, setUrls] = useState<Style>({})
  const [mediaError, setMediaError] = useState('')
  const [retry, setRetry] = useState(0)
  const plan = p.manifest ? JSON.stringify(p.manifest, null, 2) : ''
  const text = p.script ?? ''
  const [manifest, setManifest] = useState(plan)
  const [script, setScript] = useState(text)
  const [invalid, setInvalid] = useState('')
  useEffect(() => {
    let live = true
    async function load() {
      try {
        const entries = await Promise.all(
          Object.keys(files)
            .filter((k) => k !== 'artifact')
            .map(async (k) => [k, await apiRequest<string>(base + '/' + p.id + '/file/' + k)]),
        )
        if (live) {
          setUrls(Object.fromEntries(entries))
          setMediaError('')
        }
      } catch (e) {
        if (live) setMediaError(String(e))
      }
    }
    if (!p.action) void load()
    return () => {
      live = false
    }
  }, [base, p.id, p.action, files, retry])
  return (
    <>
      <h2>{p.title}</h2>
      <p>
        {config.style.brand} · {config.mode} · {config.layout} · {config.seconds}s target
      </p>
      <details>
        <summary>Source and style snapshot</summary>
        <pre>{config.excerpt}</pre>
        <pre>{JSON.stringify(config.style, null, 2)}</pre>
      </details>
      {p.error && <p role="alert">{p.error}</p>}
      {p.action && (
        <p role="status">
          Working on {p.action}…{' '}
          <button disabled={busy} onClick={() => advance('cancel')}>
            Discard pending result
          </button>
        </p>
      )}
      <fieldset disabled={busy || !!p.action}>
        <p>
          Check each quote and claim before approving. Regenerating a step replaces later results on success.
        </p>
        <button onClick={() => advance('manifest')}>{plan ? 'Regenerate' : 'Generate'} manifest</button>
        {plan && (
          <div className="short-grid">
            <section>
              <label>
                Manifest · edit JSON
                <textarea rows={19} value={manifest} onChange={(e) => setManifest(e.target.value)} />
              </label>
              {invalid && <p role="alert">{invalid}</p>}
              <button
                onClick={() => {
                  try {
                    const parsed = JSON.parse(manifest)
                    setInvalid('')
                    advance('graphic', { manifest: parsed })
                  } catch {
                    setInvalid('Check the JSON syntax.')
                  }
                }}
              >
                Approve manifest & render PNG
              </button>
              <a
                href={'data:application/json;charset=utf-8,' + encodeURIComponent(manifest)}
                download="manifest.json"
              >
                Export JSON
              </a>
              {files.png && manifest === plan && (
                <>
                  <button onClick={() => advance('script')}>
                    {text ? 'Regenerate script' : 'Approve graphic & write script'}
                  </button>
                  {text && (
                    <>
                      <label>
                        Narration
                        <textarea
                          rows={10}
                          maxLength={2400}
                          value={script}
                          onChange={(e) => setScript(e.target.value)}
                        />
                      </label>
                      <button disabled={!script.trim()} onClick={() => advance('audio', { script })}>
                        Approve script & synthesize MP3
                      </button>
                      <a
                        href={'data:text/plain;charset=utf-8,' + encodeURIComponent(script)}
                        download="script.txt"
                      >
                        Export script
                      </a>
                      {files.mp3 && script === text && (
                        <button onClick={() => advance('video')}>Approve audio & render MP4</button>
                      )}
                      {files.mp4 &&
                        script === text &&
                        (files.artifact ? (
                          <p>Saved to workspace artifacts.</p>
                        ) : (
                          <button onClick={() => advance('save')}>Save video to library</button>
                        ))}
                    </>
                  )}
                </>
              )}
            </section>
            <section>
              {mediaError && <p role="alert">{mediaError}</p>}
              {files.png && <button onClick={() => setRetry((r) => r + 1)}>Refresh private links</button>}
              {files.png && urls.png && <img src={urls.png} alt="Rendered short" />}
              {files.mp3 && urls.mp3 && <audio controls src={urls.mp3} />}
              {files.mp4 && urls.mp4 && <video controls src={urls.mp4} />}
              {Object.entries(urls).map(
                ([k, url]) =>
                  files[k] && (
                    <a key={k} href={url} target="_blank" rel="noreferrer">
                      Open {k.toUpperCase()}
                    </a>
                  ),
              )}
            </section>
          </div>
        )}
      </fieldset>
    </>
  )
}
