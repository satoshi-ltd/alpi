import { useEffect, useMemo, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import {
  Button,
  Chip,
  Fold,
  DialogFooter,
  Dropdown,
  Eyebrow,
  Field,
  Modal,
  PipelineStages,
  Textarea,
  XIcon,
} from "../primitives/index.js";
import { useNotify } from "../primitives/Notification.jsx";
import { useProfileDetail } from "../hooks/useProfileDetail.js";
import { profileLabel } from "../lib/profile-display.js";
import styles from "./CreateWorkgroupModal.module.css";
import { shortPubkey } from "../lib/pubkey.js";
import { isComposing } from "../lib/composition.js";
import { CAP_CHOICES, DEFAULT_WAIT_SECONDS, WAIT_CHOICES, capLabel, waitLabel } from "../../../common/runLimits.mjs";
import { toastFailed } from "../../../common/toastSpec.mjs";

const sentenceCase = (text) => String(text ?? "").replace(/^./, (first) => first.toUpperCase());

export default function CreateWorkgroupModal({
  open,
  profiles = [],
  connectionId = null,
  onCreated,
  onClose,
}) {
  // counts.peers avoids a per-profile detail fetch just to test hub eligibility.
  const eligibleHubs = useMemo(
    () => profiles.filter((p) => (p.counts?.peers ?? p.peers?.length ?? 0) > 0),
    [profiles],
  );

  const [hubProfile, setHubProfile] = useState(eligibleHubs[0]?.name ?? "");
  const [name, setName] = useState("");
  const [memberIds, setMemberIds] = useState([]);
  const [briefing, setBriefing] = useState("");
  const [waitSeconds, setWaitSeconds] = useState(null);
  const [budgetUsd, setBudgetUsd] = useState(null);
  const [busy, setBusy] = useState(false);
  const [importing, setImporting] = useState(false);
  const [recipeYaml, setRecipeYaml] = useState(null);
  const [recipeMeta, setRecipeMeta] = useState(null);
  const [savedRecipes, setSavedRecipes] = useState([]);
  const [paramValues, setParamValues] = useState({});
  const [inputValues, setInputValues] = useState({});
  const notify = useNotify();

  useEffect(() => {
    if (!open) return;
    setHubProfile("");
    setName("");
    setMemberIds([]);
    setBriefing("");
    setWaitSeconds(null);
    setBudgetUsd(null);
    setBusy(false);
    setImporting(false);
    setRecipeYaml(null);
    setRecipeMeta(null);
    setSavedRecipes([]);
    setParamValues({});
    setInputValues({});
  }, [open]);

  useEffect(() => {
    if (!open || recipeMeta) return;
    setHubProfile((cur) => cur || eligibleHubs[0]?.name || "");
  }, [open, eligibleHubs, recipeMeta]);

  useEffect(() => {
    setMemberIds([]);
  }, [hubProfile]);

  useEffect(() => {
    if (!open || !hubProfile || recipeMeta) return undefined;
    let cancelled = false;
    setSavedRecipes([]);
    invoke("workgroup_saved_recipes", {
      profile: hubProfile,
      ...(connectionId ? { connectionId } : {}),
    })
      .then((res) => {
        if (!cancelled) setSavedRecipes(res?.recipes || []);
      })
      .catch(() => {
        if (!cancelled) setSavedRecipes([]);
      });
    return () => {
      cancelled = true;
    };
  }, [open, hubProfile, recipeMeta, connectionId]);

  const hub = useMemo(
    () => eligibleHubs.find((p) => p.name === hubProfile) ?? null,
    [eligibleHubs, hubProfile],
  );

  const { detail: hubDetail } = useProfileDetail(connectionId, hubProfile || null);
  const peers = hubDetail?.peers ?? [];

  const isRecipe = !!recipeMeta;
  const recipeHub = recipeMeta?.hub || "";
  const declaredParams = recipeMeta?.params || {};
  const declaredInputs = recipeMeta?.inputs || {};
  const recipePipelines = recipeMeta?.pipelines || {};
  const recipePipelineKeys = Object.keys(recipePipelines);
  const recipeLaunch = recipeMeta?.launch_pipeline || null;
  const recipeIdle = recipePipelineKeys.length > 0 && !recipeLaunch;
  const paramsFilled = Object.keys(declaredParams).every(
    (k) => (paramValues[k] || "").trim().length > 0,
  );
  const inputsFilled = Object.entries(declaredInputs).every(
    ([k, spec]) => !spec.required || (inputValues[k] || "").trim().length > 0,
  );

  const canSubmit = isRecipe
    ? !busy && !importing && !!recipeHub && paramsFilled && inputsFilled
    : !busy && !importing && hubProfile && name.trim().length > 0 && memberIds.length > 0;

  function selectRecipe(meta, yaml = null) {
    setRecipeYaml(yaml);
    setRecipeMeta(meta);
    setHubProfile(meta?.hub || hubProfile);
    setBriefing(meta?.briefing || "");
    setParamValues(
      Object.fromEntries(Object.keys(meta?.params || {}).map((k) => [k, ""])),
    );
    setInputValues(
      Object.fromEntries(Object.keys(meta?.inputs || {}).map((k) => [k, ""])),
    );
  }

  async function pickRecipe() {
    if (importing) return;
    setImporting(true);
    try {
      const res = await invoke("workgroup_pick_recipe", {
        ...(connectionId ? { connectionId } : {}),
      });
      if (!res) return;
      selectRecipe(res.meta, res.yaml);
    } catch (e) {
      notify(toastFailed("Couldn’t import the workgroup", e));
    } finally {
      setImporting(false);
    }
  }

  function clearRecipe() {
    setRecipeYaml(null);
    setRecipeMeta(null);
    setParamValues({});
    setInputValues({});
    setBriefing("");
  }

  function toggleMember(peerId) {
    setMemberIds((prev) =>
      prev.includes(peerId)
        ? prev.filter((id) => id !== peerId)
        : [...prev, peerId],
    );
  }

  async function submit() {
    if (!canSubmit) return;
    setBusy(true);
    try {
      if (isRecipe) {
        const res = await invoke("workgroup_launch_recipe", {
          profile: recipeHub,
          yaml: recipeYaml,
          recipeId: recipeMeta?.id || "recipe",
          params: Object.fromEntries(
            Object.entries(paramValues).map(([k, v]) => [k, v.trim()]),
          ),
          briefing: briefing.trim() || null,
          inputs: Object.fromEntries(
            Object.entries(inputValues).filter(([, v]) => v.trim().length > 0),
          ),
          ...(connectionId ? { connectionId } : {}),
        });
        notify({
          title: res?.queued ? "Workgroup queued" : recipeIdle ? "Workgroup created" : "Workgroup launched",
          hint: res?.queued
            ? `From recipe ${recipeMeta?.id || ""} · position ${res.queue_position}`
            : recipeIdle
              ? `From recipe ${recipeMeta?.id || ""} · trigger a pipeline when ready`
              : `From recipe ${recipeMeta?.id || ""}`,
          kind: "success",
        });
        onCreated?.(res?.workgroup_id, recipeHub);
      } else {
        const wgId = await invoke("workgroup_create", {
          profile: hubProfile,
          name: name.trim(),
          memberPeerIds: memberIds,
          budgetUsd,
          quorumTimeoutSeconds: waitSeconds,
          briefing: briefing.trim() || null,
          ...(connectionId ? { connectionId } : {}),
        });
        notify({ title: `${name.trim()} created`, kind: "success", subject: { kind: "workgroup", name: name.trim(), profile: hubProfile } });
        onCreated?.(wgId, hubProfile);
      }
    } catch (e) {
      notify(toastFailed(isRecipe ? "Couldn’t launch the workgroup" : "Couldn’t create the workgroup", e));
    } finally {
      setBusy(false);
    }
  }

  if (!open) return null;

  if (eligibleHubs.length === 0) {
    return (
      <Modal open title="New workgroup" onClose={onClose} width="var(--modal-md)">
        <div className={styles.emptyState}>
          <div>
            No profile has any ALP peers yet. A workgroup needs at least one
            peer to invite as a member.
          </div>
          <div>
            Open a profile and add a peer from{" "}
            <code>Settings → peers</code>, then come back here.
          </div>
        </div>
        <div className={styles.footer}>
          <DialogFooter onCancel={onClose} cancelLabel="Close" />
        </div>
      </Modal>
    );
  }

  return (
    <Modal
      open
      title="New workgroup"
      onClose={onClose}
      closeOnBackdrop={!busy && !name.trim() && !briefing.trim() && memberIds.length === 0 && !recipeYaml}
      width={isRecipe ? "var(--modal-lg)" : "var(--modal-md)"}
    >
      <div className={styles.body}>
        <div className={styles.field}>
          <div className={styles.recipeHead}>
            <Eyebrow>Hub</Eyebrow>
            <div className={styles.recipeActions}>
              {isRecipe && (
                <Chip
                  size="sm"
                  onClick={busy ? undefined : clearRecipe}
                  tooltip="Clear recipe"
                >
                  {recipeMeta?.id || "recipe"}
                  <XIcon className={styles.recipeClearIcon} />
                </Chip>
              )}
              <Button
                variant="ghost"
                size="sm"
                loading={importing}
                onClick={pickRecipe}
              >
                Import recipe…
              </Button>
            </div>
          </div>
          {isRecipe ? (
            <div className={styles.recipeHub}>
              <Fold shape={hub?.shape} color={hub?.accent} /> @{profileLabel(recipeHub)}
              <span className={styles.recipeName}>· {recipeMeta?.name}</span>
            </div>
          ) : (
            <>
              <Dropdown
                trigger={{
                  leading: hub && <Fold shape={hub.shape} color={hub.accent} />,
                  label: hub ? `@${profileLabel(hub.name)}` : "Pick profile…",
                  trailing: hub?.model || undefined,
                }}
                direction="down"
                align="left"
                width="var(--pop-sm)"
                variant="field"
                fullWidth
              >
                {({ close }) =>
                  eligibleHubs.map((p) => (
                    <Dropdown.Row
                      key={p.name}
                      active={p.name === hubProfile}
                      leading={<Fold shape={p.shape} color={p.accent} />}
                      caption={p.model || undefined}
                      onClick={() => {
                        setHubProfile(p.name);
                        close();
                      }}
                    >
                      @{profileLabel(p.name)}
                    </Dropdown.Row>
                  ))
                }
              </Dropdown>
              {savedRecipes.length > 0 && (
                <div className={styles.savedRecipes}>
                  <Eyebrow>Saved recipes</Eyebrow>
                  <div className={styles.chips}>
                    {savedRecipes.map((recipe) => (
                      <Chip
                        key={recipe.id}
                        onClick={() => selectRecipe(recipe)}
                        tooltip={recipe.name}
                      >
                        {recipe.id}
                      </Chip>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        {!isRecipe && (
          <div className={styles.field}>
            <Eyebrow>Name</Eyebrow>
            <Field
              value={name}
              onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => {
                if (!isComposing(e) && e.key === "Enter" && canSubmit) submit();
              }}
              placeholder="team-alpha · roadmap · customers"
              spellCheck={false}
              autoFocus
            />
          </div>
        )}

        {!isRecipe && (
          <div className={styles.field}>
            <Eyebrow>Members — peers of @{profileLabel(hubProfile)}</Eyebrow>
            <div className={styles.chips}>
              {peers.map((p) => {
                const local = profiles.find((x) => x.name === p.id);
                const accent = local?.accent || "var(--accent)";
                const selected = memberIds.includes(p.id);
                return (
                  <Chip
                    key={p.id}
                    onClick={() => toggleMember(p.id)}
                    accent={selected ? accent : undefined}
                    tooltip={
                      <>
                        <div>@{p.id}</div>
                        <div>{shortPubkey(p.pubkey)}</div>
                      </>
                    }
                  >
                    <Fold shape={local?.shape} color={accent} /> @{p.id}
                  </Chip>
                );
              })}
            </div>
          </div>
        )}

        {!isRecipe && (
          <div className={styles.field}>
            <div className={styles.limits}>
              <div className={styles.field}>
                <Eyebrow>Waits for members</Eyebrow>
                <Dropdown
                  trigger={{ label: `${waitLabel(waitSeconds ?? DEFAULT_WAIT_SECONDS)}, then the round goes on` }}
                  direction="down"
                  align="left"
                  width="var(--pop-sm)"
                  variant="field"
                  fullWidth
                  aria-label={`Waits for members, ${waitLabel(waitSeconds ?? DEFAULT_WAIT_SECONDS)}`}
                >
                  {({ close }) =>
                    WAIT_CHOICES.map((s) => (
                      <Dropdown.Row
                        key={s}
                        active={s === (waitSeconds ?? DEFAULT_WAIT_SECONDS)}
                        caption={s === DEFAULT_WAIT_SECONDS ? "default" : undefined}
                        onClick={() => {
                          setWaitSeconds(s);
                          close();
                        }}
                      >
                        {waitLabel(s)}
                      </Dropdown.Row>
                    ))
                  }
                </Dropdown>
              </div>
              <div className={styles.field}>
                <Eyebrow>Spend cap</Eyebrow>
                <Dropdown
                  trigger={{ label: capLabel(budgetUsd) }}
                  direction="down"
                  align="left"
                  width="var(--pop-sm)"
                  variant="field"
                  fullWidth
                  aria-label={`Spend cap, ${capLabel(budgetUsd)}`}
                >
                  {({ close }) =>
                    CAP_CHOICES.map((usd) => (
                      <Dropdown.Row
                        key={String(usd)}
                        active={usd === budgetUsd}
                        onClick={() => {
                          setBudgetUsd(usd);
                          close();
                        }}
                      >
                        {capLabel(usd)}
                      </Dropdown.Row>
                    ))
                  }
                </Dropdown>
              </div>
            </div>
            <span className={styles.limitsHint}>
              A slow member never blocks a round past the wait. The workgroup stops spending once its total reaches the cap.
            </span>
          </div>
        )}

        <div className={styles.field}>
          <Eyebrow>Briefing</Eyebrow>
          <Textarea
            className={`ds-field ${styles.growCap}`}
            rows={3}
            value={briefing}
            onChange={(e) => setBriefing(e.target.value)}
            placeholder="what is this workgroup about?"
          />
        </div>

        {isRecipe && recipePipelineKeys.length > 0 && (
          <div className={styles.field}>
            <Eyebrow>Pipelines</Eyebrow>
            <div className={styles.recipePipelines}>
              {Object.entries(recipePipelines).map(([key, phases]) => (
                <div key={key} className={styles.recipePipeline}>
                  <div className={styles.recipePipelineHead}>
                    <span className={styles.recipePipelineName}>{key}</span>
                    <span className={styles.recipePipelineCount}>
                      {(phases || []).length} phase{(phases || []).length === 1 ? "" : "s"}
                    </span>
                    {key === recipeLaunch && (
                      <Chip size="sm" state="on">launch</Chip>
                    )}
                  </div>
                  <PipelineStages phases={phases || []} />
                </div>
              ))}
              {recipeIdle && (
                <span className={styles.recipeIdle}>
                  No launch pipeline · created idle, every chain awaits a trigger
                </span>
              )}
            </div>
          </div>
        )}

        {isRecipe && Object.entries(declaredParams).map(([k, spec]) => (
          <div className={styles.field} key={`param-${k}`}>
            <Eyebrow>{sentenceCase(k)}</Eyebrow>
            <Field
              value={paramValues[k] || ""}
              onChange={(e) =>
                setParamValues((prev) => ({ ...prev, [k]: e.target.value }))
              }
              placeholder={spec.pattern || "value"}
              spellCheck={false}
            />
          </div>
        ))}

        {isRecipe && Object.entries(declaredInputs).map(([k, spec]) => (
          <div className={styles.field} key={`input-${k}`}>
            <Eyebrow>{sentenceCase(spec.label || k)}{spec.required ? "" : " (optional)"}</Eyebrow>
            <Textarea
              className={`ds-field ${styles.growCap}`}
              rows={4}
              value={inputValues[k] || ""}
              onChange={(e) =>
                setInputValues((prev) => ({ ...prev, [k]: e.target.value }))
              }
              placeholder={spec.placeholder || `seeded into ${spec.dest || "the project"} before kickoff`}
            />
          </div>
        ))}

        <div className={styles.footer}>
          <DialogFooter
            onCancel={onClose}
            primaryLabel={isRecipe ? (recipeIdle ? "Create idle workgroup" : "Launch") : "Create"}
            primaryDisabled={!canSubmit}
            primaryLoading={busy}
            onPrimary={submit}
          />
        </div>
      </div>
    </Modal>
  );
}
