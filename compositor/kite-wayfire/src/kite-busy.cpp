// kite-busy: the pointer is the arrow with the turning ring while an app is
// being opened (owner, 2026-12-28: "show loading pointer when opening apps").
//
// The shell says what it opens (kiteshell/busy.py): begin, with the names its
// window may have, and its process when that is known. The pointer is busy from
// 150 ms after that, over everything, and until
//   - a new window of the app is on a screen (it is mapped with its first
//     picture), known by its app id or by its process or one of its parents;
//   - a window it had comes to the front or asks to (xdg-activation), or is
//     brought back by kite-away;
//   - the shell says that it failed, or its process has ended, with none left
//     in its scope (a second start of an app that runs: a little later);
//   - the screen is locked; or the seconds are over.
// Several at once: until the last one is there. A window that is put away, or
// comes and is away, is nobody's to wait for and does not count.
//
// The pointer itself is Wayfire's (patches/wayfire/40): it keeps what the
// programs wish for meanwhile, and never shows a pointer that is hidden.
//
// Battery: events and one timer, for the next moment that matters. The ring
// moves only the pointer, for as long as an app takes to open.
#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/output-layout.hpp>
#include <wayfire/output.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>

#include <cerrno>
#include <cstdio>
#include <fstream>
#include <glob.h>
#include <map>
#include <string>
#include <sys/syscall.h>
#include <unistd.h>
#include <vector>

#include "kite-away-mark.hpp"
#include "kite-busy-rules.hpp"

namespace kite
{
namespace busy
{
// As in Wayfire's patch 40: signals are found by the names of their types.
struct pointer_signal
{
    bool busy  = false;
    bool still = false;
};

/** Hears when a process ends (a pidfd in Wayfire's own loop). */
class process_t
{
    int fd = -1;
    wl_event_source *source = nullptr;
    std::function<void()> ended;

  public:
    process_t(int pid, std::function<void()> ended) : ended(std::move(ended))
    {
        fd = syscall(SYS_pidfd_open, pid, 0);
        if (fd >= 0)
        {
            source = wl_event_loop_add_fd(wf::get_core().ev_loop, fd, WL_EVENT_READABLE, [] (int, uint32_t, void *data)
            {
                auto self = static_cast<process_t*>(data);
                wl_event_source_remove(self->source);
                self->source = nullptr;
                self->ended();
                return 0;
            }, this);
        }
    }

    bool there() const
    {
        return fd >= 0;
    }

    ~process_t()
    {
        if (source)
        {
            wl_event_source_remove(source);
        }

        if (fd >= 0)
        {
            close(fd);
        }
    }

    process_t(const process_t&) = delete;
    process_t& operator =(const process_t&) = delete;
};

class kite_busy : public wf::plugin_interface_t
{
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> ipc;
    starts_t starts;
    std::map<int, std::unique_ptr<process_t>> processes;
    wf::wl_timer<false> timer;
    wf::wl_idle_call idle_sweep;
    bool able  = false;
    bool shown = false;
    uint32_t number = 0;

    static bool still()
    {
        auto option = wf::get_core().config.get_option<bool>("kite-animate/reduce_motion");
        return option && option->get_value();
    }

    /** After every change, and when it is time. */
    void look()
    {
        const auto now  = wf::get_current_time();
        const bool busy = starts.busy(now);
        if (busy != shown)
        {
            shown = busy;
            pointer_signal ev{busy, busy && still()};
            wf::get_core().emit(&ev);
        }

        timer.disconnect();
        if (const auto next = starts.next(now))
        {
            timer.set_timeout(std::max<int64_t>(1, next - now), [this] { look(); });
        }

        idle_sweep.run_once([this] ()
        {
            for (auto it = processes.begin(); it != processes.end();)
            {
                const bool wanted = std::any_of(starts.all.begin(), starts.all.end(), [&] (auto& one) { return one.pid == it->first; });
                it = wanted ? std::next(it) : processes.erase(it);
            }
        });
    }

    // ------------------------------------------------------ its processes --

    /** The process of VIEW and its parents, itself first. */
    static std::vector<int> family_of(wayfire_view view)
    {
        pid_t pid = 0;
        auto surface = view->get_wlr_surface();
        if (!surface)
        {
            return {};
        }

#if WF_HAS_XWAYLAND
        if (auto xw = wlr_xwayland_surface_try_from_wlr_surface(surface))
        {
            pid = xw->pid;
        } else
#endif
        if (auto client = view->get_client())
        {
            wl_client_get_credentials(client, &pid, nullptr, nullptr);
        }

        return family_of(pid);
    }

    static std::vector<int> family_of(pid_t pid)
    {
        std::vector<int> family;
        while ((pid > 1) && (family.size() < 32))
        {
            family.push_back(pid);
            // "123 (a name) S 1 ...": the name may hold anything
            std::ifstream file("/proc/" + std::to_string(pid) + "/stat");
            std::string line;
            std::getline(file, line);
            const auto name = line.rfind(')');
            int parent = 0;
            if ((name == std::string::npos) || (std::sscanf(line.c_str() + name + 1, " %*c %d", &parent) != 1))
            {
                break;
            }

            pid = parent;
        }

        return family;
    }

    /** Has the app that was begun as PID left others in its scope (kiteshell/
     *  appscope.py: app-kite-NAME-PID.scope)? Some begin the real one and end. */
    static bool left_others(int pid)
    {
        const std::string uid  = std::to_string(getuid());
        const std::string path = "/sys/fs/cgroup/user.slice/user-" + uid + ".slice/user@" + uid +
            ".service/app.slice/app-kite-*-" + std::to_string(pid) + ".scope/cgroup.events";
        glob_t found{};
        bool lives = false;
        if (glob(path.c_str(), GLOB_NOSORT, nullptr, &found) == 0)
        {
            for (size_t i = 0; i < found.gl_pathc; i++)
            {
                std::ifstream file(found.gl_pathv[i]);
                std::string key;
                int value = 0;
                while (file >> key >> value)
                {
                    lives = lives || ((key == "populated") && value);
                }
            }
        }

        globfree(&found);
        return lives;
    }

    // ------------------------------------------------------- its windows --

    static bool locked()
    {
        for (auto *output : wf::get_core().output_layout->get_outputs())
        {
            if (output->is_inhibited())
            {
                return true;
            }
        }

        return false;
    }

    void there(wayfire_view any, bool is_new)
    {
        auto view = wf::toplevel_cast(any);
        if (starts.all.empty() || !view || !view->is_mapped() || !view->get_output())
        {
            return; // (one that is away is on no screen)
        }

        const auto family = family_of(view);
        if (is_new ? starts.window(view->get_app_id(), family) : starts.activated(view->get_app_id(), family))
        {
            look();
        }
    }

    wf::signal::connection_t<wf::view_mapped_signal> on_mapped = [this] (wf::view_mapped_signal *ev)
    {
        there(ev->view, true);
        mapped_now = ev->view->get_id(); // Wayfire asks for the focus for it next: that is no second news
        idle_mapped.run_once([this] { mapped_now = 0; });
    };
    uint32_t mapped_now = 0;
    wf::wl_idle_call idle_mapped;

    wf::signal::connection_t<wf::view_focus_request_signal> on_focus_request = [this] (wf::view_focus_request_signal *ev)
    {
        if (ev->view && (ev->view->get_id() != mapped_now))
        {
            there(ev->view, false);
        }
    };

    wf::signal::connection_t<away::attention_signal> on_attention = [this] (away::attention_signal *ev)
    {
        there(ev->view, false);
    };

    wf::signal::connection_t<away::back_signal> on_back = [this] (away::back_signal *ev) { there(ev->view, false); };

    /** The lock screen takes the keyboard. */
    wf::signal::connection_t<wf::keyboard_focus_changed_signal> on_focus = [this] (auto)
    {
        if (!starts.all.empty() && locked())
        {
            starts.end_all();
            look();
        }
    };

    // --------------------------------------------------------------- IPC --

    wf::ipc::method_callback on_begin = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "app", string);
        WFJSON_OPTIONAL_FIELD(data, "ids", array);
        WFJSON_OPTIONAL_FIELD(data, "seconds", number);
        WFJSON_OPTIONAL_FIELD(data, "token", string);
        std::vector<std::string> ids{data["app"]};
        for (auto& id : data.value("ids", nlohmann::json::array()))
        {
            if (!id.is_string() || (ids.size() > 32))
            {
                return wf::ipc::json_error("ids are up to 32 words");
            }

            ids.push_back(id);
        }

        const std::string token = data.value("token", "kite-busy-" + std::to_string(++number));
        if (!locked())
        {
            starts.begin(token, ids, data.value("seconds", 10.0), wf::get_current_time());
            look();
        }

        auto out = wf::ipc::json_ok();
        out["token"] = token;
        return out;
    };

    wf::ipc::method_callback on_process = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "token", string);
        WFJSON_EXPECT_FIELD(data, "pid", number_unsigned);
        const auto number = data["pid"].get<uint64_t>();
        if ((number > 1) && (number < INT32_MAX) && starts.process(data["token"], (int)number))
        {
            const int pid = (int)number;
            auto process  = std::make_unique<process_t>(pid, [this, pid] () { ended(pid); });
            const bool lives = process->there();
            processes[pid] = std::move(process);
            if (!lives && (errno == ESRCH))
            {
                ended(pid); // already
            }
        }

        return wf::ipc::json_ok();
    };

    void ended(int pid)
    {
        if (!left_others(pid))
        {
            auto front = starts.all.empty() ? nullptr : wf::get_core().seat->get_active_view();
            starts.ended(pid, wf::get_current_time(), front ? front->get_app_id() : "",
                front ? family_of(front) : std::vector<int>{});
            look();
        }
    }

    wf::ipc::method_callback on_tray = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "pid", number_unsigned);
        const auto number = data["pid"].get<uint64_t>();
        if (!starts.all.empty() && (number > 1) && (number < INT32_MAX))
        {
            starts.tray(family_of((pid_t)number));
            look();
        }

        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback on_end = [this] (nlohmann::json data)
    {
        WFJSON_EXPECT_FIELD(data, "token", string);
        starts.end(data["token"]);
        look();
        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback on_state = [this] (nlohmann::json)
    {
        auto out = wf::ipc::json_ok();
        out["busy"]   = shown;
        out["starts"] = nlohmann::json::array();
        for (auto& one : starts.all)
        {
            out["starts"].push_back({{"token", one.token}, {"ids", one.ids}, {"pid", one.pid}});
        }

        return out;
    };

  public:
    void init() override
    {
        auto& core = wf::get_core();
        able = core.has_data("kite-busy/core");
        if (!able)
        {
            LOGI("kite-busy: not before the next sign-in, this Wayfire is an older one");
            return;
        }

        core.connect(&on_mapped);
        core.connect(&on_focus_request);
        core.connect(&on_attention);
        core.connect(&on_back);
        core.connect(&on_focus);
        ipc->register_method("kite-busy/begin", on_begin);
        ipc->register_method("kite-busy/process", on_process);
        ipc->register_method("kite-busy/end", on_end);
        ipc->register_method("kite-busy/tray", on_tray);
        ipc->register_method("kite-busy/state", on_state);
    }

    void fini() override
    {
        if (!able)
        {
            return;
        }

        for (auto m : {"begin", "process", "end", "tray", "state"})
        {
            ipc->unregister_method(std::string("kite-busy/") + m);
        }

        starts.end_all();
        look();
        timer.disconnect();
        idle_sweep.disconnect();
        idle_mapped.disconnect();
        processes.clear();
    }
};
}
}

DECLARE_WAYFIRE_PLUGIN(kite::busy::kite_busy);
