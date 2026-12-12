import { useState, type FormEvent } from "react";
import {
  useCompleteTask,
  useCreateTask,
  useTasks,
  type Task,
} from "../../api/hooks/useTasks";
import { EmptyState } from "../../components/EmptyState";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";

const labels = fr.tasks;

const due = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "Africa/Conakry",
});

function NewTask() {
  const create = useCreateTask();
  const [title, setTitle] = useState("");
  const [date, setDate] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate(
      // The API reads a time without offset as the time of Conakry.
      { title, due_at: date || null },
      {
        onSuccess: () => {
          setTitle("");
          setDate("");
        },
      },
    );
  }

  return (
    <form className="section" onSubmit={submit}>
      <label htmlFor="task-title">{labels.name}</label>
      <input
        id="task-title"
        required
        maxLength={200}
        value={title}
        onChange={(event) => setTitle(event.target.value)}
      />
      <label htmlFor="task-due">{labels.due}</label>
      <div className="row">
        <input
          id="task-due"
          type="datetime-local"
          value={date}
          onChange={(event) => setDate(event.target.value)}
        />
        <button className="pri" disabled={create.isPending}>
          {labels.add}
        </button>
      </div>
      {create.isError && <p className="error">{create.error.message}</p>}
    </form>
  );
}

function Item({ task }: { task: Task }) {
  const complete = useCompleteTask();
  return (
    <div className="item">
      <b>{task.title}</b>
      <p className="mut">
        {task.due_at && due.format(new Date(task.due_at))}
        {task.created_by === "agent" && ` · ${labels.byAgent}`}
      </p>
      {task.done_at ? (
        <Pill tone="grn">{labels.doneLabel}</Pill>
      ) : (
        <button
          type="button"
          className="sm"
          disabled={complete.isPending}
          onClick={() => complete.mutate(task.id)}
        >
          {labels.done}
        </button>
      )}
      {complete.isError && <p className="error">{complete.error.message}</p>}
    </div>
  );
}

function List() {
  const tasks = useTasks();

  if (tasks.isError) return <EmptyState message={labels.error} />;
  if (!tasks.data) return <EmptyState message={labels.loading} />;
  if (tasks.data.length === 0) return <EmptyState message={labels.empty} />;
  return tasks.data.map((task) => <Item key={task.id} task={task} />);
}

export function Tasks() {
  return (
    <Panel title={labels.title}>
      <NewTask />
      <List />
    </Panel>
  );
}
