import type {
  CreatorInfo,
  PrivacyLevel,
  TikTokSubmission,
} from "../../api/hooks/useTikTok";
import fr from "../../i18n/fr.json";

export type Choices = Omit<
  TikTokSubmission,
  "caption" | "consent" | "mode" | "scheduled_at"
>;

export const NO_CHOICE: Choices = {
  privacy_level: null,
  allow_comment: false,
  allow_duet: false,
  allow_stitch: false,
  disclose: false,
  your_brand: false,
  branded: false,
};

type Props = {
  creator: CreatorInfo;
  audited: boolean;
  choices: Choices;
  onChange: (choices: Choices) => void;
};

type CheckProps = {
  label: string;
  help?: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
};

function Check({ label, help, checked, disabled, onChange }: CheckProps) {
  return (
    <label className="row check">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span>
        {label}
        {help && <span className="mut"> {help}</span>}
      </span>
    </label>
  );
}

function Privacy({ creator, audited, choices, onChange }: Props) {
  const refused = (level: PrivacyLevel) =>
    (!audited && level !== "SELF_ONLY") ||
    (choices.branded && level === "SELF_ONLY");

  return (
    <label>
      {fr.tiktok.privacy}
      <select
        required
        value={choices.privacy_level ?? ""}
        onChange={(event) =>
          onChange({
            ...choices,
            privacy_level: event.target.value as PrivacyLevel,
          })
        }
      >
        <option value="" disabled>
          {fr.tiktok.choose}
        </option>
        {creator.privacy_options.map((level) => (
          <option key={level} value={level} disabled={refused(level)}>
            {fr.tiktok.privacyLevels[level]}
          </option>
        ))}
      </select>
    </label>
  );
}

function Disclosure({ audited, choices, onChange }: Props) {
  const set = (change: Partial<Choices>) => onChange({ ...choices, ...change });
  // Branded content cannot be private, the only choice before the audit.
  const noBranded = !audited || choices.privacy_level === "SELF_ONLY";

  return (
    <fieldset>
      <Check
        label={fr.tiktok.disclose}
        checked={choices.disclose}
        onChange={(disclose) =>
          set({ disclose, your_brand: false, branded: false })
        }
      />
      {choices.disclose && (
        <>
          <Check
            label={fr.tiktok.yourBrand}
            help={fr.tiktok.yourBrandHelp}
            checked={choices.your_brand}
            onChange={(your_brand) => set({ your_brand })}
          />
          <Check
            label={fr.tiktok.branded}
            help={noBranded ? fr.tiktok.brandedPrivate : fr.tiktok.brandedHelp}
            checked={choices.branded}
            disabled={noBranded}
            onChange={(branded) => set({ branded })}
          />
          <p className="note">
            {choices.branded
              ? fr.tiktok.labelPartnership
              : choices.your_brand
                ? fr.tiktok.labelPromotional
                : fr.tiktok.chooseBrand}
          </p>
        </>
      )}
    </fieldset>
  );
}

/** Nothing is preselected: TikTok requires each choice to come from the user. */
export function TikTokChoices(props: Props) {
  const { creator, audited, choices, onChange } = props;
  const interactions = [
    ["allow_comment", fr.tiktok.comment, creator.comment_disabled],
    ["allow_duet", fr.tiktok.duet, creator.duet_disabled],
    ["allow_stitch", fr.tiktok.stitch, creator.stitch_disabled],
  ] as const;

  return (
    <>
      <p>
        <b>
          {fr.tiktok.account} {creator.nickname}
        </b>
        <br />
        <span className="mut">
          {fr.tiktok.maxDuration} {creator.max_duration_s}
        </span>
      </p>
      {!audited && <p className="note">{fr.tiktok.unaudited}</p>}
      <Privacy {...props} />
      <fieldset>
        <legend className="mut">{fr.tiktok.allow}</legend>
        {interactions.map(([name, label, disabled]) => (
          <Check
            key={name}
            label={label}
            checked={choices[name]}
            disabled={disabled}
            onChange={(checked) => onChange({ ...choices, [name]: checked })}
          />
        ))}
      </fieldset>
      <Disclosure {...props} />
    </>
  );
}
