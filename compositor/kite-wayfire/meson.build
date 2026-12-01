project('kite-wayfire', 'cpp',
    version: '0.4.0',
    license: 'MIT',
    meson_version: '>=0.60.0',
    default_options: ['cpp_std=c++17', 'warning_level=2', 'buildtype=release'])

# KiteOS's own Wayfire plug-ins, built against Debian 13's wayfire-dev (0.9).
wayfire = dependency('wayfire', version: ['>=0.9.0', '<0.10'])
wlroots = dependency('wlroots-0.18')
wfconfig = dependency('wf-config')

add_project_arguments(['-DWLR_USE_UNSTABLE', '-DWAYFIRE_PLUGIN'], language: 'cpp')

plugin_dir = wayfire.get_variable(pkgconfig: 'plugindir')
metadata_dir = wayfire.get_variable(pkgconfig: 'metadatadir')

shared_module('kite-animate', 'src/kite-animate.cpp',
    dependencies: [wayfire, wlroots, wfconfig],
    install: true,
    install_dir: plugin_dir)

cairo = dependency('cairo')
pango = dependency('pangocairo')

shared_module('kite-decor', 'src/kite-decor.cpp',
    dependencies: [wayfire, wlroots, wfconfig, cairo, pango],
    install: true,
    install_dir: plugin_dir)

shared_module('kite-place', 'src/kite-place.cpp',
    dependencies: [wayfire, wlroots, wfconfig],
    install: true,
    install_dir: plugin_dir)

shared_module('kite-scale-titles', 'src/kite-scale-titles.cpp',
    dependencies: [wayfire, wlroots, wfconfig, cairo, pango],
    install: true,
    install_dir: plugin_dir)

install_data('metadata/kite-animate.xml', 'metadata/kite-decor.xml', 'metadata/kite-place.xml',
    'metadata/kite-scale-titles.xml',
    install_dir: metadata_dir)

# The easing table check (meson test).
easing_table = executable('easing-table', 'tests/easing-table.cpp',
    include_directories: include_directories('src'))
test('easing-table', easing_table, args: ['--check'])
