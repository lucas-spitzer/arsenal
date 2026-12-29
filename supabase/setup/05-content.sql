-- Apply after storage setup, including on existing installations.
begin;
create table if not exists public.content_profiles (
  workspace_id uuid primary key references public.workspaces on delete cascade,
  style jsonb not null,
  assets jsonb not null default '{}'
);
create table if not exists public.content_projects (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces on delete cascade,
  phase text not null check (phase in ('I','II')),
  title text not null,
  config jsonb not null,
  manifest jsonb,
  script text,
  files jsonb not null default '{}',
  revision integer not null default 0,
  job uuid,
  action text,
  pending jsonb,
  error text,
  created_at timestamptz not null default now()
);
create index if not exists content_by_workspace on public.content_projects(workspace_id, phase, created_at desc);
alter table public.content_profiles enable row level security;
alter table public.content_projects enable row level security;
revoke all on public.content_profiles, public.content_projects from public, anon, authenticated;
grant all on public.content_profiles, public.content_projects to service_role;

insert into storage.buckets(id,name,public,allowed_mime_types)
values ('foundry-content','foundry-content',false,array['image/png','audio/mpeg','video/mp4'])
on conflict (id) do update set public = false;

-- Only explicitly saved final videos enter the artifact library.
alter table public.artifacts drop constraint artifacts_type_check;
alter table public.artifacts add constraint artifacts_type_check check
  (artifact_type in ('electronic_book','narration_audio','wiki_json','study_material','audiobook','content'));
update storage.buckets set allowed_mime_types = array_append(allowed_mime_types, 'video/mp4')
where id = 'sources' and not ('video/mp4' = any(allowed_mime_types));

create or replace function public.content_admin_id(admin_email text)
returns uuid language sql stable security definer set search_path = '' as $$
  select u.id from auth.users u join public.approved_users a on lower(a.email) = lower(u.email)
  where lower(u.email) = lower(admin_email) and a.role = 'admin' and a.is_active
    and u.deleted_at is null
$$;
revoke all on function public.content_admin_id(text) from public, anon, authenticated;
grant execute on function public.content_admin_id(text) to service_role;

-- Serialize save and cancellation. A stale worker cannot publish an artifact.
create or replace function public.save_content_video(project uuid, token uuid, bytes_count bigint)
returns void language plpgsql set search_path = '' as $$
declare p public.content_projects;
begin
  select * into p from public.content_projects where id=project and job=token and action='save' for update;
  if not found then return; end if;
  insert into public.artifacts(id,workspace_id,phase,artifact_type,format,filename,storage_path,file_size_bytes,manifest)
  values(token,p.workspace_id,p.phase,'content','mp4','short-' || token || '.mp4',
         p.workspace_id || '/content/' || token || '.mp4',bytes_count,jsonb_build_object('title',p.title));
  update public.content_projects set files=files || jsonb_build_object('artifact',token),
    action=null,job=null,pending=null,revision=revision+1 where id=project;
end $$;
revoke all on function public.save_content_video(uuid,uuid,bigint) from public,anon,authenticated;
grant execute on function public.save_content_video(uuid,uuid,bigint) to service_role;
commit;
