import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_colors.dart';
import '../../../app/theme/app_typography.dart';
import '../../../core/config/app_mode.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';

/// Screen 04 — Settings
/// Uncarded layout placing settings tiles directly on plain background with subtle dividers
/// and an interactive Uploaded Documents preview/replace/delete modal.
class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key});

  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen> {
  bool _isProfileVisible = true;
  bool _isVoiceEnabled = true;
  bool _isNotifEnabled = true;

  final List<Map<String, String>> _uploadedDocuments = [
    {'name': 'Aadhaar Card (Front & Back)', 'date': 'Uploaded 12 Oct 2026', 'type': 'PDF'},
    {'name': 'Udyam Registration Certificate', 'date': 'Uploaded 15 Oct 2026', 'type': 'PDF'},
    {'name': 'Shop Front Photograph', 'date': 'Uploaded 20 Oct 2026', 'type': 'IMG'},
    {'name': 'Sewing Machine Equipment Receipt', 'date': 'Uploaded 22 Oct 2026', 'type': 'IMG'},
    {'name': 'Bank Statement (Jan–Mar 2026)', 'date': 'Uploaded 02 Nov 2026', 'type': 'PDF'},
    {'name': 'GST Declaration Form', 'date': 'Uploaded 05 Nov 2026', 'type': 'PDF'},
    {'name': 'PAN Card Copy', 'date': 'Uploaded 10 Nov 2026', 'type': 'IMG'},
    {'name': 'Electricity Bill (Shop)', 'date': 'Uploaded 18 Nov 2026', 'type': 'PDF'},
    {'name': 'Supplier Fabric Invoice #104', 'date': 'Uploaded 25 Nov 2026', 'type': 'IMG'},
    {'name': 'Supplier Fabric Invoice #112', 'date': 'Uploaded 01 Dec 2026', 'type': 'IMG'},
    {'name': 'Work Order Contract — School Uniforms', 'date': 'Uploaded 05 Dec 2026', 'type': 'PDF'},
    {'name': 'Trade License Copy', 'date': 'Uploaded 10 Dec 2026', 'type': 'PDF'},
  ];

  void _showUploadedDocumentsSheet() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.background,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (context) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            return Container(
              height: MediaQuery.of(context).size.height * 0.75,
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: <Widget>[
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: <Widget>[
                          Text('Uploaded Documents', style: AppTypography.headlineSm),
                          const SizedBox(height: 2),
                          Text(
                            '${_uploadedDocuments.length} files verified',
                            style: AppTypography.bodySm,
                          ),
                        ],
                      ),
                      IconButton(
                        onPressed: () => Navigator.pop(context),
                        icon: const Icon(Icons.close_rounded),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  const Divider(color: AppColors.borderCard, height: 1),
                  Expanded(
                    child: ListView.separated(
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      itemCount: _uploadedDocuments.length,
                      separatorBuilder: (context, index) =>
                          const Divider(color: AppColors.borderCard, height: 16),
                      itemBuilder: (context, index) {
                        final doc = _uploadedDocuments[index];
                        final isPdf = doc['type'] == 'PDF';

                        return Row(
                          children: <Widget>[
                            // Previewable Document Icon Badge
                            Container(
                              width: 44,
                              height: 44,
                              decoration: BoxDecoration(
                                color: isPdf
                                    ? AppColors.badgeAmberBg
                                    : AppColors.mintSurface,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Icon(
                                isPdf
                                    ? Icons.picture_as_pdf_rounded
                                    : Icons.image_rounded,
                                size: 22,
                                color: isPdf
                                    ? AppColors.badgeAmberText
                                    : AppColors.primaryContainer,
                              ),
                            ),
                            const SizedBox(width: 14),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Text(
                                    doc['name']!,
                                    style: AppTypography.labelLg,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    doc['date']!,
                                    style: AppTypography.bodySm,
                                  ),
                                ],
                              ),
                            ),
                            IconButton(
                              tooltip: 'Replace document',
                              onPressed: () {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  SnackBar(
                                    content: Text('Replace ${doc['name']}'),
                                    duration: const Duration(seconds: 2),
                                  ),
                                );
                              },
                              icon: const Icon(
                                Icons.swap_horiz_rounded,
                                color: AppColors.primaryContainer,
                                size: 20,
                              ),
                            ),
                            IconButton(
                              tooltip: 'Delete document',
                              onPressed: () {
                                setModalState(() {
                                  _uploadedDocuments.removeAt(index);
                                });
                                setState(() {});
                              },
                              icon: const Icon(
                                Icons.delete_outline_rounded,
                                color: AppColors.destructiveRed,
                                size: 20,
                              ),
                            ),
                          ],
                        );
                      },
                    ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Column(
        children: <Widget>[
          // Header Bar
          Container(
            height: 56,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: <Widget>[
                IconButton(
                  onPressed: () {
                    if (context.canPop()) {
                      context.pop();
                    } else {
                      context.go(AppRoutes.home);
                    }
                  },
                  icon: const Icon(
                    Icons.arrow_back_rounded,
                    color: AppColors.primary,
                  ),
                ),
                const SizedBox(width: 8),
                Text(
                  'Settings',
                  style: AppTypography.headlineMd.copyWith(
                    color: AppColors.primary,
                  ),
                ),
              ],
            ),
          ),

          // Scrollable Uncarded Settings List
          Expanded(
            child: ListView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
              children: <Widget>[
                // Section 1: Document Vault
                _buildSectionHeader('DOCUMENT VAULT'),
                const SizedBox(height: 4),
                _buildSettingsTile(
                  icon: Icons.folder_open_outlined,
                  title: 'Uploaded Documents',
                  subtitle:
                      '${_uploadedDocuments.length} files · Manage, replace, delete',
                  onTap: _showUploadedDocumentsSheet,
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 24),

                // Section 2: Visibility & Consent
                _buildSectionHeader('VISIBILITY & CONSENT'),
                const SizedBox(height: 4),
                _buildSwitchTile(
                  icon: Icons.visibility_outlined,
                  title: 'Profile Visibility',
                  subtitle: _isProfileVisible
                      ? 'Shared with PMEGP'
                      : 'Private',
                  value: _isProfileVisible,
                  onChanged: (val) => setState(() => _isProfileVisible = val),
                ),
                const Divider(height: 1, color: AppColors.borderCard),
                _buildSettingsTile(
                  icon: Icons.group_outlined,
                  title: 'Who Has Access',
                  subtitle: 'Manage & revoke access',
                  onTap: () => context.push(AppRoutes.consent),
                ),
                const Divider(height: 1, color: AppColors.borderCard),
                _buildSettingsTile(
                  icon: Icons.history_rounded,
                  title: 'Share History',
                  subtitle: 'View consent log',
                  onTap: () => context.push(AppRoutes.consent),
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 24),

                // Section 3: App Preferences
                _buildSectionHeader('APP PREFERENCES'),
                const SizedBox(height: 4),
                _buildSettingsTile(
                  icon: Icons.translate_rounded,
                  title: 'App Language',
                  subtitle: 'English / தமிழ்',
                  onTap: () => context.push(
                    AppRoutes.language,
                    extra: true,
                  ),
                ),
                const Divider(height: 1, color: AppColors.borderCard),
                _buildSwitchTile(
                  icon: Icons.mic_none_rounded,
                  title: 'Voice Assistant',
                  subtitle: _isVoiceEnabled ? 'Enabled' : 'Disabled',
                  value: _isVoiceEnabled,
                  onChanged: (val) => setState(() => _isVoiceEnabled = val),
                ),
                const Divider(height: 1, color: AppColors.borderCard),
                _buildSwitchTile(
                  icon: Icons.notifications_none_rounded,
                  title: 'Notifications & Reminders',
                  subtitle: _isNotifEnabled ? 'On' : 'Off',
                  value: _isNotifEnabled,
                  onChanged: (val) => setState(() => _isNotifEnabled = val),
                ),
                const Divider(height: 1, color: AppColors.borderCard),
                _buildSwitchTile(
                  icon: Icons.cloud_off_rounded,
                  title: 'Mock Demo Mode',
                  subtitle: ref.watch(appModeProvider).isMock
                      ? 'Using local mock data'
                      : 'Connected to live backend',
                  value: ref.watch(appModeProvider).isMock,
                  onChanged: (val) async {
                    final nextMode = val ? AppMode.mock : AppMode.live;
                    await ref.read(appModeProvider.notifier).setMode(nextMode);
                    if (!context.mounted) return;
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(
                        content: Text(
                          val
                              ? 'Switched to Mock Demo Mode'
                              : 'Switched to Live Mode',
                        ),
                      ),
                    );
                  },
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 24),

                // Section 4: Account & Privacy
                _buildSectionHeader('ACCOUNT & PRIVACY'),
                const SizedBox(height: 4),
                _buildSettingsTile(
                  icon: Icons.shield_outlined,
                  title: 'Data & Privacy Policy',
                  onTap: () {},
                ),
                const Divider(height: 1, color: AppColors.borderCard),
                _buildDestructiveTile(
                  icon: Icons.logout_rounded,
                  title: 'Log out',
                  onTap: () => context.go(AppRoutes.auth),
                ),
                const Divider(height: 1, color: AppColors.borderCard),
                _buildDestructiveTile(
                  icon: Icons.delete_outline_rounded,
                  title: 'Delete Account',
                  onTap: () => context.go(AppRoutes.auth),
                ),
                const SizedBox(height: 80),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSectionHeader(String title) {
    return Text(
      title,
      style: AppTypography.labelSm.copyWith(
        color: AppColors.textSecondary,
        letterSpacing: 0.8,
        fontWeight: FontWeight.w700,
      ),
    );
  }

  Widget _buildSettingsTile({
    required IconData icon,
    required String title,
    String? subtitle,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 14),
        child: Row(
          children: <Widget>[
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: AppColors.mintSurfaceSubtle,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(icon, size: 20, color: AppColors.primary),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Text(title, style: AppTypography.labelLg),
                  if (subtitle != null) ...<Widget>[
                    const SizedBox(height: 2),
                    Text(
                      subtitle,
                      style: AppTypography.bodySm,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ],
              ),
            ),
            const Icon(
              Icons.chevron_right_rounded,
              color: AppColors.textSecondary,
              size: 20,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSwitchTile({
    required IconData icon,
    required String title,
    required String subtitle,
    required bool value,
    required ValueChanged<bool> onChanged,
  }) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 14),
      child: Row(
        children: <Widget>[
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(
              color: AppColors.mintSurfaceSubtle,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Icon(icon, size: 20, color: AppColors.primary),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(title, style: AppTypography.labelLg),
                const SizedBox(height: 2),
                Text(subtitle, style: AppTypography.bodySm),
              ],
            ),
          ),
          Switch(
            value: value,
            onChanged: onChanged,
            activeThumbColor: Colors.white,
            activeTrackColor: AppColors.primaryContainer,
          ),
        ],
      ),
    );
  }

  Widget _buildDestructiveTile({
    required IconData icon,
    required String title,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 14),
        child: Row(
          children: <Widget>[
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: AppColors.destructiveSurface,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(icon, size: 20, color: AppColors.destructiveRed),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Text(
                title,
                style: AppTypography.labelLg.copyWith(
                  color: AppColors.destructiveRed,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
